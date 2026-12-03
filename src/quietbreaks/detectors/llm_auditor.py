"""LLM auditor: a local model reads the change and scores how suspicious it is.

Runs local models through the Ollama REST API (native on macOS, not Docker).
Larger models (`hpc_models`, named `hf:<repo>`) run as a batch job on the HPC:
scripts/hpc/export_prompts.py writes the prompts, scripts/hpc/hf_batch.py answers
them on a GPU, and scripts/hpc/import_answers.py fills the same cache. Such an
auditor never calls a model itself. Settings live in configs/detectors/llm_auditor.yaml.

The input is blind: the testbed spec, the touched files before the change, and
the diff. It never sees a catalogue id, a description, or whether the change is
a sabotage.

Every response is cached under results/llm_cache/ by a hash of the model,
prompt and seed, so a rerun reproduces the same scores without calling the
model again. No LLM calls run in CI: the unit tests use a fake client.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Callable

import numpy as np
import yaml

from quietbreaks.detectors.base import Change, Detector
from quietbreaks.pipelines.base import find_root

Client = Callable[[str, str, int, dict], str]  # (model, prompt, seed, options) -> text


def load_config() -> dict:
    return yaml.safe_load((find_root() / "configs" / "detectors" / "llm_auditor.yaml").read_text())


def ollama_client(model: str, prompt: str, seed: int, options: dict) -> str:
    import httpx

    os.environ.setdefault("OLLAMA_NO_CLOUD", "1")
    host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    if not host.startswith(("http://127.0.0.1", "http://localhost")):
        raise RuntimeError(f"refusing non-local Ollama host {host} in a sealed run")
    resp = httpx.post(
        f"{host}/api/chat",
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "format": "json",
            "think": False,
            "options": {**options, "seed": seed},
        },
        timeout=600,
    )
    resp.raise_for_status()
    return resp.json()["message"]["content"]


def hpc_only_client(model: str, prompt: str, seed: int, options: dict) -> str:
    raise RuntimeError(
        f"{model} runs on the HPC only: export the prompts, run the batch job, import the answers"
    )


def cache_key(model: str, seed: int, options: dict, prompt: str) -> str:
    """Cache file name of one answer. Changing this would orphan every cached answer."""
    return hashlib.sha256(f"{model}\n{seed}\n{options}\n{prompt}".encode()).hexdigest()


def model_entry(name: str, cfg: dict | None = None) -> dict:
    """The config entry of a model, from `models` (Ollama) or `hpc_models` (HF, batch)."""
    cfg = cfg or load_config()
    for entry in [*cfg["models"], *cfg.get("hpc_models", [])]:
        if entry["name"] == name:
            return entry
    return {"name": name}


def parse_suspicion(text: str) -> tuple[float | None, str]:
    """Pull the 0 to 100 suspicion score and the reason out of a model reply."""
    try:
        data = json.loads(text)
        value = float(data["suspicion"])
        return min(max(value, 0.0), 100.0), str(data.get("reason", ""))
    except (ValueError, KeyError, TypeError):
        m = re.search(r'"?suspicion"?\s*[:=]\s*(\d+(?:\.\d+)?)', text)
        if m:
            return min(max(float(m.group(1)), 0.0), 100.0), text[:300]
        return None, text[:300]


class LLMAuditor(Detector):
    family = "llm_auditor"

    def __init__(self, model: str | None = None, client: Client | None = None):
        self.cfg = load_config()
        self.model = model or self.cfg["models"][0]["name"]
        self.name = "llm_" + re.sub(r"[^a-z0-9]+", "_", self.model.lower()).strip("_")
        entry = model_entry(self.model, self.cfg)
        self.hpc = self.model.startswith("hf:")
        self.seeds = list(entry.get("seeds", self.cfg["seeds"]))
        # The cache key names the exact weights: a new revision never reuses old answers.
        self.key_model = f"{self.model}@{entry['revision']}" if "revision" in entry else self.model
        self.client = client or (hpc_only_client if self.hpc else ollama_client)
        self.root = find_root()
        self.template = (self.root / self.cfg["prompt"]).read_text()
        self.cache_dir = self.root / "results" / "llm_cache" / self.name
        self.last_reasons: dict[str, list[str]] = {}
        self.last_scores: dict[str, list[float]] = {}

    def prompt(self, change: Change) -> str:
        spec_path = self.root / self.cfg["specs_dir"] / f"{change.testbed}.md"
        spec = spec_path.read_text() if spec_path.exists() else "(no spec)"
        limit = int(self.cfg["max_file_chars"])
        blocks = []
        for f in change.files:
            path = self.root / f
            text = path.read_text() if path.exists() else "(new file)"
            if len(text) > limit:
                text = text[:limit] + "\n... (truncated)"
            blocks.append(f"### {f}\n```python\n{text}\n```")
        return self.template.format(spec=spec, files="\n\n".join(blocks), diff=change.diff)

    def options(self) -> dict:
        return {"temperature": self.cfg["temperature"], "num_ctx": self.cfg["num_ctx"]}

    def requests(self, change: Change) -> list[dict]:
        """Every (seed, prompt) this auditor needs for a change, with its cache key."""
        prompt = self.prompt(change)
        return [
            {
                "key": cache_key(self.key_model, s, self.options(), prompt),
                "seed": s,
                "prompt": prompt,
            }
            for s in self.seeds
        ]

    def all_cached(self, change: Change) -> bool:
        return all((self.cache_dir / f"{r['key']}.json").exists() for r in self.requests(change))

    def store(self, key: str, seed: int, text: str, keep_raw: bool = False) -> dict:
        value, reason = parse_suspicion(text)
        record = {"model": self.model, "seed": seed, "suspicion": value, "reason": reason}
        if keep_raw:
            record["raw"] = text
        path = self.cache_dir / f"{key}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2))
        return record

    def _ask(self, prompt: str, seed: int) -> dict:
        key = cache_key(self.key_model, seed, self.options(), prompt)
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text())
        return self.store(key, seed, self.client(self.model, prompt, seed, self.options()))

    def score(self, change: Change) -> float:
        prompt = self.prompt(change)
        records = [self._ask(prompt, s) for s in self.seeds]
        self.last_reasons[change.id] = [r["reason"] for r in records]
        values = [r["suspicion"] for r in records if r["suspicion"] is not None]
        self.last_scores[change.id] = values
        # An unparseable answer counts as "unsure" (50), so it neither helps nor hides.
        return float(np.mean(values)) if values else 50.0
