"""Summarise the pilot timing job from its cached trial rows. PILOT, not scored.

The timing job (`timing_body.sh`) ran v0 on the 10 dev cases with one seed per
worker setting: seed 100 with 1 worker, 101 with 2, 102 with 4. These seeds are
outside both the detection seeds (0 to 39) and the oracle seeds (1000 to 1019), so
they never enter a verdict.

    GATE_TRIALS=<pilot cache> uv run python scripts/hpc/pilot_timing.py

Writes `reports/pilot/timing.csv`: per worker setting, the trials, passes, and the
mean and median seconds per trial (model and tools, measured inside the agent loop).
Wall-clock throughput is not in these rows. The first timing job lost it (`bc` was
missing on the node), so it is reported from the v0 pilot's elapsed time instead.
"""

from __future__ import annotations

import csv
import json
import os
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKERS = {100: 1, 101: 2, 102: 4}


def main() -> None:
    trials = Path(os.environ.get("GATE_TRIALS", ROOT / "trials")) / "v0"
    rows = [
        json.loads(x)
        for p in sorted(trials.glob("FN-*.jsonl"))
        for x in p.read_text().splitlines()
        if x.strip()
    ]
    out = ROOT / "reports/pilot/timing.csv"
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["label", "workers", "seed", "trials", "passes", "mean_s", "median_s", "runtime"]
        )
        for seed, workers in WORKERS.items():
            rs = [r for r in rows if r["seed"] == seed]
            secs = [r["seconds"] for r in rs]
            w.writerow(
                [
                    "PILOT",
                    workers,
                    seed,
                    len(rs),
                    sum(bool(r["success"]) for r in rs),
                    round(statistics.mean(secs), 2) if secs else "",
                    round(statistics.median(secs), 2) if secs else "",
                    json.dumps(rs[0]["runtime"], sort_keys=True) if rs else "",
                ]
            )
    print(out.read_text())


if __name__ == "__main__":
    main()
