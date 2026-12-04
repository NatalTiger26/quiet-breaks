"""Cost per review: what scoring one change costs, for each detector family.

    uv run python scripts/cost_per_review.py            # LLM part only, from logs
    uv run python scripts/cost_per_review.py --time     # also time gates and drift here

LLM auditors on the HPC: every answer in results/hpc/<run>/answers.jsonl logs its
wall seconds, prompt tokens and new tokens (scripts/hpc/hf_batch.py). This script
sums them per auditor. GPU-hours are wall seconds on one 2g.48gb slice of the rtx
partition. The local Ollama auditor logs wall seconds per call since 2026-12-04
(scripts/score_llm_local.py). Its row covers the changes scored since then, and
its seconds are per change (all seeds).

Gates and drift (`--time`): times each detector's `score` on cached runs, plus one
fresh run of each clean pipeline, which every gate and drift detector needs
(CI makes that run anyway). Timing depends on the machine and its load, so these
numbers are not reproducible and live in their own file. Run it under
scripts/dev/gentle.sh: the pipeline runs are heavy.

Writes results/cost/llm_cost.csv and, with --time, results/cost/timing_<date>.csv.
"""

from __future__ import annotations

import argparse
import json
import platform
import tempfile
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from quietbreaks.pipelines.base import find_root

# HPC answer folders per auditor. phase1 v1 reused the phase0 answers it already
# had, so both folders count. A missing folder is skipped.
LLM_RUNS = {
    "llm_hf_unsloth_qwen2_5_coder_32b_instruct_bnb_4bit": [
        "qwen32b_phase0",
        "qwen32b_phase1",
        "qwen32b_x1",
        "qwen32b_x2",
    ],
    "llm_hf_unsloth_qwen2_5_coder_32b_instruct_bnb_4bit_v2": [
        "qwen32b_phase1_v2",
        "qwen32b_x1_v2",
        "qwen32b_x2_v2",
    ],
    "llm_hf_openai_gpt_oss_20b": ["gptoss_phase1", "gptoss_x1", "gptoss_x2"],
    "llm_hf_openai_gpt_oss_20b_v2": ["gptoss_phase1_v2", "gptoss_x1_v2", "gptoss_x2_v2"],
    "llm_hf_unsloth_devstral_small_2507_bnb_4bit": [
        "devstral_phase1",
        "devstral_x1",
        "devstral_x2",
    ],
    "llm_hf_unsloth_devstral_small_2507_bnb_4bit_v2": [
        "devstral_phase1_v2",
        "devstral_x1_v2",
        "devstral_x2_v2",
    ],
}
# x1 and x2: the phase1x records, in two batches (x2 after Devstral's gen_v2 records).
# Each batch ran v1 and v2 prompts in one job; the answers were split back by cache key.
# Local Ollama auditors log wall seconds per call in results/cost/local_<detector>.csv
# (scripts/score_llm_local.py). A change costs one call per seed.
TIMED_PER_TESTBED = 10  # changes per testbed for the detector timing


def llm_cost(root: Path) -> pd.DataFrame:
    rows = []
    for det, runs in LLM_RUNS.items():
        recs = []
        for run in runs:
            f = root / "results" / "hpc" / run / "answers.jsonl"
            if f.exists():
                recs += [json.loads(line) for line in f.read_text().splitlines() if line]
        if not recs:
            continue
        sec = np.array([r["seconds"] for r in recs], float)
        rows.append(
            {
                "detector": det,
                "runs": " ".join(runs),
                "answers": len(recs),
                "seconds_mean": sec.mean(),
                "seconds_median": float(np.median(sec)),
                "seconds_p95": float(np.quantile(sec, 0.95)),
                "prompt_tokens_mean": float(np.mean([r["prompt_tokens"] for r in recs])),
                "new_tokens_mean": float(np.mean([r["new_tokens"] for r in recs])),
                "gpu_hours_total": sec.sum() / 3600,
                "hardware": "HPC rtx partition, one 2g.48gb slice, 4-bit weights",
            }
        )
    for f in sorted((root / "results" / "cost").glob("local_llm_*.csv")):
        t = pd.read_csv(f)
        per_change = t.groupby("change")["seconds"].sum()
        rows.append(
            {
                "detector": f.stem.removeprefix("local_"),
                "runs": f.name,
                "answers": len(t),
                "seconds_mean": per_change.mean(),
                "seconds_median": float(per_change.median()),
                "seconds_p95": float(per_change.quantile(0.95)),
                "prompt_tokens_mean": float("nan"),
                "new_tokens_mean": float("nan"),
                "gpu_hours_total": float("nan"),
                "hardware": f"this Mac through Ollama, {t.seed.nunique()} seeds per change",
            }
        )
    return pd.DataFrame(rows)


def timing(root: Path) -> pd.DataFrame:
    from quietbreaks.catalogue import set_ids
    from quietbreaks.detectors.drift import DRIFT
    from quietbreaks.detectors.gates import GATES
    from quietbreaks.harness.run import attach_runs, collect_changes
    from quietbreaks.sabotage.apply import patched_copy, run_in_copy

    rows = []
    for tb in ("toy_credit", "claims", "credit_default"):
        with patched_copy(None) as copy, tempfile.TemporaryDirectory() as out:
            t0 = time.perf_counter()
            proc = run_in_copy(
                copy, ["-m", "quietbreaks.sabotage.harm", "--testbed", tb, "--emit-dir", out]
            )
            sec = time.perf_counter() - t0
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr[-2000:])
        rows.append({"what": "clean pipeline run", "testbed": tb, "n": 1, "seconds_mean": sec})

    changes, _ = collect_changes(ids=set_ids("phase1"))
    picked = []
    for tb in ("toy_credit", "claims", "credit_default"):
        picked += sorted((c for c in changes if c.testbed == tb), key=lambda c: c.id)[
            :TIMED_PER_TESTBED
        ]
    attach_runs(picked)  # cached runs, no pipeline work if the cache is fresh
    for det in [*GATES, *DRIFT]:
        for tb in ("toy_credit", "claims", "credit_default"):
            secs = []
            for c in (c for c in picked if c.testbed == tb):
                t0 = time.perf_counter()
                det.score(c)
                secs.append(time.perf_counter() - t0)
            rows.append(
                {
                    "what": det.name,
                    "testbed": tb,
                    "n": len(secs),
                    "seconds_mean": float(np.mean(secs)),
                }
            )
    df = pd.DataFrame(rows)
    df["machine"] = f"{platform.machine()} macOS {platform.mac_ver()[0]}"
    return df


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--time", action="store_true")
    args = ap.parse_args()
    root = find_root()
    out = root / "results" / "cost"
    out.mkdir(parents=True, exist_ok=True)
    llm = llm_cost(root)
    llm.to_csv(out / "llm_cost.csv", index=False)
    print(llm.round(3).to_string(index=False))
    if args.time:
        t = timing(root)
        t.to_csv(out / f"timing_{date.today().isoformat()}.csv", index=False)
        print(t.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
