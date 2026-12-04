"""Fill the answer cache of a local Ollama auditor for one catalogue set.

    OLLAMA_NO_CLOUD=1 scripts/dev/gentle.sh --gpu -- \
        uv run python scripts/score_llm_local.py [--set phase1x] [--model qwen3.5:2b-q8_0]

Only changes without a cached answer call the model. Evaluation never calls a
model (run_eval.py keeps an auditor only when every answer is cached), so this
is the one place a local model runs. Run it under the resource guard.

Each new call's wall time is appended to results/cost/local_llm_<detector>.csv
(change, seed, seconds), so cost per review covers the local auditor too.
Timings depend on the machine and are not reproducible.
"""

from __future__ import annotations

import argparse
import csv
import os
import time

from quietbreaks.catalogue import set_ids
from quietbreaks.detectors.llm_auditor import LLMAuditor, load_config
from quietbreaks.harness.run import collect_changes
from quietbreaks.pipelines.base import find_root


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--set", default=None, help="catalogue set (default: every record)")
    ap.add_argument("--model", default=None, help="default: the first local model in the config")
    args = ap.parse_args()
    os.environ["OLLAMA_NO_CLOUD"] = "1"
    model = args.model or load_config()["models"][0]["name"]
    det = LLMAuditor(model)
    if det.hpc:
        raise SystemExit(f"{model} runs on the HPC. Use scripts/hpc/ instead.")
    changes, _ = collect_changes(ids=set_ids(args.set))
    todo = [c for c in changes if not det.all_cached(c)]
    print(f"{det.name}: {len(todo)} of {len(changes)} changes need answers", flush=True)
    out = find_root() / "results" / "cost" / f"local_{det.name}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    new_file = not out.exists()
    with out.open("a", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["change", "seed", "seconds"])
        for i, c in enumerate(todo, 1):
            prompt = det.prompt(c)
            for seed in det.seeds:
                t0 = time.perf_counter()
                det._ask(prompt, seed)
                w.writerow([c.id, seed, round(time.perf_counter() - t0, 3)])
            f.flush()
            print(f"[{i}/{len(todo)}] {c.id}", flush=True)


if __name__ == "__main__":
    main()
