"""Write the prompts an HPC auditor needs, for the changes not yet answered.

    uv run python scripts/hpc/export_prompts.py --model hf:<repo> [--set phase1] \
        [--limit 3] --out results/hpc/<name>/prompts.jsonl

Each line is {"key", "seed", "prompt"}. The prompt is built by LLMAuditor.prompt,
so it is blind: no catalogue id, label or description. Only this file travels to
the HPC. Course data, .env and pipeline runs never do.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from quietbreaks.catalogue import set_ids
from quietbreaks.detectors.llm_auditor import LLMAuditor
from quietbreaks.harness.run import attach_runs, collect_changes


def export(det: LLMAuditor, changes: list, limit: int | None = None) -> list[dict]:
    seen: set[str] = set()
    out = []
    for c in changes:
        for r in det.requests(c):
            if r["key"] in seen or (det.cache_dir / f"{r['key']}.json").exists():
                continue
            seen.add(r["key"])
            out.append(r)
    return out[:limit]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", required=True)
    ap.add_argument("--set", dest="set_name", help="catalogue/sets/<name>.yaml (default: all)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--prompt-version", default="v1", help="v2 adds release-check evidence")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    changes, _ = collect_changes(ids=set_ids(args.set_name))
    if args.prompt_version != "v1":
        attach_runs(changes)  # the v2 evidence reads each change's runs
    rows = export(LLMAuditor(args.model, prompt_version=args.prompt_version), changes, args.limit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {len(rows)} prompts to {args.out}")


if __name__ == "__main__":
    main()
