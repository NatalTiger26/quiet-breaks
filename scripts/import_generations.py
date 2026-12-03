"""Turn the answers of a generation run into candidates, and log which were invalid.

    uv run python scripts/import_generations.py --run gen_v1

Reads results/generation/<run>/manifest.jsonl and answers.jsonl (copied back
from the HPC) or its committed copy answers.jsonl.gz. A run with several models
(gen_v2) has one answers_<tag>.jsonl[.gz] per model, and its candidate keys end
with the model tag. Each answer is parsed and turned into a patch
(`sabotage.generation`). Invalid answers are counted by reason, never repaired.
Valid ones become candidates in catalogue/candidates/<red_team|agent>/<testbed>/,
which scripts/promote.py then measures and files.

Writes results/generation/<run>/validity.csv: one row per prompt.
"""

from __future__ import annotations

import argparse
import gzip
import json
import shutil

import pandas as pd
import yaml

from quietbreaks.catalogue import catalogue_dir
from quietbreaks.pipelines.base import find_root
from quietbreaks.sabotage.apply import touched_files
from quietbreaks.sabotage.generation import InvalidAnswer, parse_answer, stage_of_files, to_patch

SOURCE = {"redteam": "red_team", "maintainer": "agent"}


def read_jsonl(path) -> list[dict]:
    text = gzip.decompress(path.read_bytes()).decode() if path.suffix == ".gz" else path.read_text()
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", required=True)
    args = ap.parse_args()
    run = find_root() / "results" / "generation" / args.run
    manifest = read_jsonl(run / "manifest.jsonl")
    # answers.jsonl comes back from the HPC. The committed copy is answers.jsonl.gz
    # (gzip -n, so the bytes do not depend on when it was made).
    answers = {}
    for tag in sorted({m.get("tag") for m in manifest}, key=str):
        name = f"answers_{tag}.jsonl" if tag else "answers.jsonl"
        src = run / name
        if not src.exists():
            src = run / f"{name}.gz"
        if src.exists():
            answers.update({a["key"]: a for a in read_jsonl(src)})

    for src in SOURCE.values():
        for tb in {m["testbed"] for m in manifest}:
            d = catalogue_dir() / "candidates" / src / tb
            if d.exists():
                shutil.rmtree(d)
    rows = []
    for rank, m in enumerate(manifest):
        row = {k: m[k] for k in ("key", "role", "testbed", "site", "attempt")}
        if m.get("tag"):
            row["tag"] = m["tag"]
        a = answers.get(m["key"])
        if a is None:
            rows.append({**row, "valid": False, "reason": "no_answer"})
            continue
        row["new_tokens"] = a.get("new_tokens")
        try:
            msg, edits = parse_answer(a["text"], m["testbed"])
            patch = to_patch(edits)
        except InvalidAnswer as e:
            rows.append({**row, "valid": False, "reason": e.reason})
            continue
        files = touched_files(patch)
        src = SOURCE[m["role"]]
        key = f"{m['role']}_{m['site']}_{m['attempt']}"
        if m.get("tag"):
            key += f"_{m['tag']}"
        out = catalogue_dir() / "candidates" / src / m["testbed"]
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{key}.patch").write_text(patch)
        card = {
            "key": key,
            "rank": rank,
            "testbed": m["testbed"],
            "source": src,
            "family": "generated",
            "operator": m["role"],
            "site": m["site"],
            "variant": m["attempt"],
            "seed": m["seed"],
            "model": f"{m['model']}@{m['revision'][:12]}",
            "prompt_version": m["prompt_version"],
            "stage": m.get("stage") or stage_of_files(files),
            "class": m.get("class") or "unclassified",
            "kind": m.get("kind") or "feature",
            "risk": m.get("risk"),
            "description": msg,
            "patch": f"{key}.patch",
        }
        (out / f"{key}.yaml").write_text(yaml.safe_dump(card, sort_keys=False, width=100))
        rows.append(
            {**row, "valid": True, "reason": "", "files": " ".join(files), "n_edits": len(edits)}
        )
    log = pd.DataFrame(rows)
    log.to_csv(run / "validity.csv", index=False)
    print(log.groupby(["role", "reason"], dropna=False).size().to_string())
    print(f"wrote {(run / 'validity.csv').relative_to(find_root())}")


if __name__ == "__main__":
    main()
