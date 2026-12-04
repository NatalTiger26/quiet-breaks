"""Split one HPC answers file back into one file per prompts file, by cache key.

    uv run python scripts/hpc/split_answers.py results/hpc/qwen32b_x1_both/answers.jsonl \
        results/hpc/qwen32b_x1 results/hpc/qwen32b_x1_v2

To save a model load, a job can answer the v1 and v2 prompts of a batch in one
go: concatenate the two prompts.jsonl files into a `_both` folder and run that.
This script writes <folder>/answers.jsonl for each given folder, holding the
answers whose `key` is in <folder>/prompts.jsonl. import_answers.py then reads
each folder with its own --prompt-version. Every answer must land in exactly one
folder, and every prompt must have an answer, or the script stops.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    answers = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines() if line]
    by_key = {a["key"]: a for a in answers}
    if len(by_key) != len(answers):
        raise SystemExit("an answer key appears twice")
    used = 0
    for folder in map(Path, sys.argv[2:]):
        keys = [json.loads(line)["key"] for line in (folder / "prompts.jsonl").open() if line]
        missing = [k for k in keys if k not in by_key]
        if missing:
            raise SystemExit(f"{folder}: {len(missing)} prompts have no answer")
        (folder / "answers.jsonl").write_text("".join(json.dumps(by_key[k]) + "\n" for k in keys))
        used += len(keys)
        print(f"{folder}: {len(keys)} answers")
    if used != len(answers):
        raise SystemExit(f"{len(answers) - used} answers match no prompts file")


if __name__ == "__main__":
    main()
