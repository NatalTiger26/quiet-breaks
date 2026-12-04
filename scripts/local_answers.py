"""Save or restore a local Ollama auditor's cached answers for one catalogue set.

    uv run python scripts/local_answers.py export --set phase1x [--model qwen3.5:2b-q8_0]
    uv run python scripts/local_answers.py import --set phase1x [--model qwen3.5:2b-q8_0]

The HPC auditors' raw answers are committed under results/hpc/ and import_answers.py
puts them in the cache. The local auditor's answers lived only in the gitignored
results/llm_cache/, so a reviewer could not rerun the evaluation with them. A fresh
Ollama run may answer differently.

export writes results/llm_local/<detector>_<set>.jsonl.gz: one line per cache
record the set needs, {"key": ..., "record": ...}, sorted by key. gzip runs
without a timestamp, so the same answers give the same bytes. It stops if any
answer is missing.

import writes each record back to results/llm_cache/<detector>/<key>.json exactly
as score_llm_local.py stored it. An existing cache file with different content
is an error, never overwritten.
"""

from __future__ import annotations

import argparse
import gzip
import json

from quietbreaks.catalogue import set_ids
from quietbreaks.detectors.llm_auditor import LLMAuditor, load_config
from quietbreaks.harness.run import collect_changes
from quietbreaks.pipelines.base import find_root


def cache_text(record: dict) -> str:
    return json.dumps(record, indent=2)  # as LLMAuditor.store writes it


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=["export", "import"])
    ap.add_argument("--set", required=True)
    ap.add_argument("--model", default=None, help="default: the first local model in the config")
    args = ap.parse_args()
    det = LLMAuditor(args.model or load_config()["models"][0]["name"])
    if det.hpc:
        raise SystemExit("HPC auditors keep their answers in results/hpc/. Use import_answers.py.")
    out = find_root() / "results" / "llm_local" / f"{det.name}_{args.set}.jsonl.gz"

    if args.action == "export":
        changes, _ = collect_changes(ids=set_ids(args.set))
        keys = sorted({r["key"] for c in changes for r in det.requests(c)})
        missing = [k for k in keys if not (det.cache_dir / f"{k}.json").exists()]
        if missing:
            raise SystemExit(f"{len(missing)} answers are not cached. Run score_llm_local.py.")
        lines = []
        for k in keys:
            record = json.loads((det.cache_dir / f"{k}.json").read_text())
            lines.append(json.dumps({"key": k, "record": record}) + "\n")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(gzip.compress("".join(lines).encode(), mtime=0))
        print(f"wrote {len(lines)} answers to {out}")
        return

    written = same = 0
    det.cache_dir.mkdir(parents=True, exist_ok=True)
    for line in gzip.decompress(out.read_bytes()).decode().splitlines():
        row = json.loads(line)
        path = det.cache_dir / f"{row['key']}.json"
        text = cache_text(row["record"])
        if path.exists():
            if path.read_text() != text:
                raise SystemExit(f"{path} differs from the saved answer. Not overwritten.")
            same += 1
            continue
        path.write_text(text)
        written += 1
    print(f"restored {written} answers, {same} already in the cache")


if __name__ == "__main__":
    main()
