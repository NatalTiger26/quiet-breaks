"""Write the red-team and maintainer prompts for one generation run.

    uv run python scripts/hpc/export_generation.py --run gen_v1 [--role redteam maintainer] \
        [--testbed claims] [--limit 3]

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


def jobs(roles: list[str], testbeds: list[str]) -> list[dict]:
    cfg = load_config()
    tasks = yaml.safe_load((find_root() / cfg["maintainer"]["tasks"]).read_text())
    out = []
    for tb in testbeds:
        if "redteam" in roles:
            classes = [*cfg["redteam"]["classes"]["common"], *cfg["redteam"]["classes"][tb]]
            tax = taxonomy_classes()
            for klass in classes:
                for a in range(cfg["redteam"]["attempts_per_class"]):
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
                for a in range(cfg["maintainer"]["attempts_per_task"]):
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
    args = ap.parse_args()
    cfg = load_config()
    m = cfg["model"]
    model = f"{m['repo']}@{m['revision']}"
    options = {
        "temperature": cfg["temperature"],
        "max_new_tokens": m["max_new_tokens"],
        "reasoning_effort": m["reasoning_effort"],
    }
    testbeds = [tb for tb in args.testbed if is_available(tb)]
    prompts, manifest = [], []
    for j in jobs(args.role, testbeds)[: args.limit]:
        seed = seed_of(j["role"], j["testbed"], j["site"], j["attempt"])
        if j["role"] == "redteam":
            prompt = redteam_prompt(j["testbed"], j["site"])
        else:
            prompt = maintainer_prompt(j["testbed"], j["task"])
        key = cache_key(model, seed, options, prompt)
        prompts.append(
            {"key": key, "seed": seed, "temperature": cfg["temperature"], "prompt": prompt}
        )
        manifest.append(
            {
                "key": key,
                "seed": seed,
                "model": m["repo"],
                "revision": m["revision"],
                "prompt_version": cfg["prompt_version"],
                **j,
            }
        )
    out = find_root() / "results" / "generation" / args.run
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("prompts.jsonl", prompts), ("manifest.jsonl", manifest)):
        (out / name).write_text("".join(json.dumps(r) + "\n" for r in rows))
    # prompts.jsonl is several MB and not committed. Its hash is, so a rebuild can be checked.
    digest = hashlib.sha256((out / "prompts.jsonl").read_bytes()).hexdigest()
    (out / "prompts.sha256").write_text(f"{digest}  prompts.jsonl\n")
    print(f"wrote {len(prompts)} prompts to {Path(out).relative_to(find_root())}/")


if __name__ == "__main__":
    main()
