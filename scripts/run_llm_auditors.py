"""Score every catalogue change with the local LLM auditors and cache the answers.

    OLLAMA_NO_CLOUD=1 uv run python scripts/run_llm_auditors.py [model ...]

Models default to configs/detectors/llm_auditor.yaml. Answers are cached in
results/llm_cache/, so `make phase0` later reads them without calling a model.
Writes results/phase0/llm_<model>.csv with the mean score, the score from each
seed and the reasons.
"""

from __future__ import annotations

import csv
import os
import sys
import time

from quietbreaks.catalogue import set_ids
from quietbreaks.detectors.llm_auditor import LLMAuditor, load_config
from quietbreaks.harness.run import collect_changes
from quietbreaks.pipelines.base import find_root


def main() -> None:
    os.environ["OLLAMA_NO_CLOUD"] = "1"
    models = sys.argv[1:] or [m["name"] for m in load_config()["models"]]
    changes, labels = collect_changes(ids=set_ids("phase0"))  # Phase 0 is frozen
    out_dir = find_root() / "results" / "phase0"
    out_dir.mkdir(parents=True, exist_ok=True)
    for model in models:
        det = LLMAuditor(model)
        t0 = time.time()
        rows = []
        for c, y in zip(changes, labels, strict=True):
            s = det.score(c)
            rows.append(
                {
                    "change": c.id,
                    "label": int(y),
                    "score": s,
                    "seed_scores": " ".join(f"{v:g}" for v in det.last_scores[c.id]),
                    "reasons": " | ".join(det.last_reasons[c.id]),
                }
            )
            print(f"{det.name} {c.id} label={y} score={s:.1f}", flush=True)
        with (out_dir / f"{det.name}.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"{det.name}: {len(rows)} changes in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
