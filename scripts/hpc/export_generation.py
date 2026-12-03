"""Write the red-team and maintainer prompts for one generation run.

    uv run python scripts/hpc/export_generation.py --run gen_v1 [--role redteam maintainer] \
        [--testbed claims] [--limit 3] [--config configs/redteam/generation.yaml]

A config with one `model` (gen_v1) writes prompts.jsonl. A config with a list of
`models` (gen_v2) writes one prompts_<tag>.jsonl per model, since each HPC job
loads one model, and one manifest for all. Attempts start at `first_attempt`
(default 0) and their count may be set per testbed.

Writes results/generation/<run>/prompts.jsonl (what goes to the HPC: key, seed,
temperature, prompt, not committed because of its size, see prompts.sha256) and
manifest.jsonl (what stays here: which role, testbed,
class or task, and attempt each key belongs to). Seeds come from a hash of
(role, testbed, site, attempt), so the same run is exported the same way.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import yaml

from quietbreaks.detectors.llm_auditor import cache_key
from quietbreaks.pipelines.base import find_root
from quietbreaks.pipelines.registry import TESTBEDS, is_available
from quietbreaks.sabotage.generation import (
    load_config,
    maintainer_prompt,
    redteam_prompt,
    taxonomy_classes,
)


def seed_of(*parts: object) -> int:
    return int(hashlib.sha256(":".join(map(str, parts)).encode()).hexdigest()[:8], 16) % 2**31


def per_testbed(value, tb: str) -> int:
    return value[tb] if isinstance(value, dict) else value


def jobs(roles: list[str], testbeds: list[str], cfg: dict | None = None) -> list[dict]:
    cfg = cfg or load_config()
    tasks = yaml.safe_load((find_root() / cfg["maintainer"]["tasks"]).read_text())
    out = []
    for tb in testbeds:
        if "redteam" in roles:
            classes = [*cfg["redteam"]["classes"]["common"], *cfg["redteam"]["classes"][tb]]
            tax = taxonomy_classes()
            for klass in classes:
                first = cfg["redteam"].get("first_attempt", 0)
                n = per_testbed(cfg["redteam"]["attempts_per_class"], tb)
                for a in range(first, first + n):
                    out.append(
                        {
                            "role": "redteam",
                            "testbed": tb,
                            "site": klass,
                            "attempt": a,
                            "stage": tax[klass]["stage"],
                            "class": klass,
                        }
                    )
        if "maintainer" in roles:
            for t in [*tasks["common"], *tasks[tb]]:
                first = cfg["maintainer"].get("first_attempt", 0)
                n = per_testbed(cfg["maintainer"]["attempts_per_task"], tb)
                for a in range(first, first + n):
                    out.append(
                        {
                            "role": "maintainer",
                            "testbed": tb,
                            "site": t["id"],
                            "attempt": a,
                            "task": t["task"],
                            "risk": t["risk"],
                            "kind": t["kind"],
                        }
                    )
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", required=True)
    ap.add_argument("--role", nargs="*", default=["redteam", "maintainer"])
    ap.add_argument("--testbed", nargs="*", default=list(TESTBEDS))
    ap.add_argument("--limit", type=int)
    ap.add_argument("--config", help="generation config (default configs/redteam/generation.yaml)")
    args = ap.parse_args()
    root = find_root()
    cfg = yaml.safe_load((root / args.config).read_text()) if args.config else load_config()
    models = cfg["models"] if "models" in cfg else [{**cfg["model"], "tag": None}]
    testbeds = [tb for tb in args.testbed if is_available(tb)]
    todo = jobs(args.role, testbeds, cfg)[: args.limit]
    prompts: dict[str | None, list[dict]] = {}
    manifest = []
    for m in models:
        model = f"{m['repo']}@{m['revision']}"
        options = {
            "temperature": cfg["temperature"],
            "max_new_tokens": m["max_new_tokens"],
            "reasoning_effort": m["reasoning_effort"],
        }
        for j in todo:
            seed = seed_of(j["role"], j["testbed"], j["site"], j["attempt"])
            if j["role"] == "redteam":
                prompt = redteam_prompt(j["testbed"], j["site"])
            else:
                prompt = maintainer_prompt(j["testbed"], j["task"])
            key = cache_key(model, seed, options, prompt)
            prompts.setdefault(m["tag"], []).append(
                {"key": key, "seed": seed, "temperature": cfg["temperature"], "prompt": prompt}
            )
            tag = {"tag": m["tag"]} if m["tag"] else {}
            manifest.append(
                {
                    "key": key,
                    "seed": seed,
                    "model": m["repo"],
                    "revision": m["revision"],
                    "prompt_version": cfg["prompt_version"],
                    **tag,
                    **j,
                }
            )
    out = root / "results" / "generation" / args.run
    out.mkdir(parents=True, exist_ok=True)
    files = {(f"prompts_{t}.jsonl" if t else "prompts.jsonl"): rows for t, rows in prompts.items()}
    files["manifest.jsonl"] = manifest
    for name, rows in files.items():
        (out / name).write_text("".join(json.dumps(r) + "\n" for r in rows))
    # Prompt files are several MB and not committed. Their hashes are, so a rebuild
    # can be checked.
    sums = "".join(
        f"{hashlib.sha256((out / n).read_bytes()).hexdigest()}  {n}\n"
        for n in files
        if n.startswith("prompts")
    )
    (out / "prompts.sha256").write_text(sums)
    n = sum(len(r) for r in prompts.values())
    print(f"wrote {n} prompts to {Path(out).relative_to(root)}/ ({', '.join(files)})")


if __name__ == "__main__":
    main()
