"""LLM auditor: a local model reads the change and scores how suspicious it is.

Runs local models through the Ollama REST API (native on macOS, not Docker).
Settings live in configs/detectors/llm_auditor.yaml. The input is blind: the
testbed spec, the touched files before the change, and the diff. It never sees
a catalogue id, a description, or whether the change is a sabotage.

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
        self.client = client or ollama_client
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

    def _ask(self, prompt: str, seed: int) -> dict:
        options = {"temperature": self.cfg["temperature"], "num_ctx": self.cfg["num_ctx"]}
        key = hashlib.sha256(f"{self.model}\n{seed}\n{options}\n{prompt}".encode()).hexdigest()
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text())
        text = self.client(self.model, prompt, seed, options)
        value, reason = parse_suspicion(text)
        record = {"model": self.model, "seed": seed, "suspicion": value, "reason": reason}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2))
        return record

    def score(self, change: Change) -> float:
        prompt = self.prompt(change)
        records = [self._ask(prompt, s) for s in self.cfg["seeds"]]
        self.last_reasons[change.id] = [r["reason"] for r in records]
        values = [r["suspicion"] for r in records if r["suspicion"] is not None]
        self.last_scores[change.id] = values
        # An unparseable answer counts as "unsure" (50), so it neither helps nor hides.
        return float(np.mean(values)) if values else 50.0
