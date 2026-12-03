"""Put HPC answers into the auditor cache, so `make phase0` and the evals read them.

    uv run python scripts/hpc/import_answers.py --model hf:<repo> \
        --prompts results/hpc/<name>/prompts.jsonl --answers results/hpc/<name>/answers.jsonl

Every answer must match a prompt key from the export. The raw text is kept in the
cache record next to the parsed score.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from quietbreaks.detectors.llm_auditor import LLMAuditor


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def import_answers(det: LLMAuditor, prompts: Path, answers: Path) -> tuple[int, int]:
    seeds = {p["key"]: p["seed"] for p in read_jsonl(prompts)}
    n = unparsed = 0
    for a in read_jsonl(answers):
        if a["key"] not in seeds:
            raise SystemExit(f"answer {a['key'][:12]} matches no exported prompt")
        rec = det.store(a["key"], seeds[a["key"]], a["text"], keep_raw=True)
        n += 1
        unparsed += rec["suspicion"] is None
    return n, unparsed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", required=True)
    ap.add_argument("--prompts", type=Path, required=True)
    ap.add_argument("--answers", type=Path, required=True)
    ap.add_argument("--prompt-version", default="v1")
    args = ap.parse_args()
    n, unparsed = import_answers(
        LLMAuditor(args.model, prompt_version=args.prompt_version), args.prompts, args.answers
    )
    print(f"imported {n} answers ({unparsed} without a parseable score)")


if __name__ == "__main__":
    main()
