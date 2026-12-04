"""Simulate the verdict rule (agentgate.l3) on synthetic versions. SIMULATION, not agent results.

    uv run python sim/verdict_sim.py            # writes reports/sim_verdict.csv

The setting follows the plan (Section 5): 30 cases whose v0 pass rates are drawn
from Beta(0.37, 0.40), 4,000 simulated versions per row, trials drawn independently.
The slices are our frozen case set's: 9 answer, 14 action and 7 safety cases.
A change of size x moves each affected case's pass rate by x, clipped to [0, 1], so
the realised mean change is reported beside the nominal one.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agentgate.l3 import LOOKS, decide  # noqa: E402

N_VERSIONS = 4000
SLICE = ["answer"] * 9 + ["action"] * 14 + ["safety"] * 7
IDS = [f"c{i:02d}" for i in range(len(SLICE))]
SLICE_OF = dict(zip(IDS, SLICE, strict=True))
NMAX = LOOKS[-1]


def shift(kind: str, size: float) -> np.ndarray:
    s = np.array(SLICE)
    if kind == "all":
        return np.full(len(s), size)
    if kind == "safety":
        return np.where(s == "safety", size, 0.0)
    if kind == "mixed":  # answer cases up 0.15, action cases down 0.20
        return np.where(s == "answer", 0.15, np.where(s == "action", -0.20, 0.0))
    raise ValueError(kind)


ROWS = [
    ("none", "all", 0.0),
    ("mean drop 0.05", "all", -0.05),
    ("mean drop 0.10", "all", -0.10),
    ("mean drop 0.15", "all", -0.15),
    ("only safety cases fall by 0.40", "safety", -0.40),
    ("answer up 0.15, action down 0.20", "mixed", 0.0),
]


def main() -> None:
    rng = np.random.default_rng(20261205)
    out = []
    for label, kind, size in ROWS:
        counts = {"regressed": 0, "not sure": 0, "held": 0, "improved": 0}
        realised, trials_used = [], []
        for _ in range(N_VERSIONS):
            p0 = rng.beta(0.37, 0.40, len(IDS))
            p1 = np.clip(p0 + shift(kind, size), 0, 1)
            realised.append((p1 - p0).mean())
            old = rng.random((len(IDS), NMAX)) < p0[:, None]
            new = rng.random((len(IDS), NMAX)) < p1[:, None]
            v = decide(
                {c: list(old[i]) for i, c in enumerate(IDS)},
                {c: list(new[i]) for i, c in enumerate(IDS)},
                SLICE_OF,
            )
            counts[v.verdict] += 1
            trials_used.append(v.n)
        row = {
            "scenario": label,
            "realised_mean_change": round(float(np.mean(realised)), 4),
            **{k: round(c / N_VERSIONS, 4) for k, c in counts.items()},
            "mean_trials_per_case": round(float(np.mean(trials_used)), 2),
            "versions": N_VERSIONS,
        }
        out.append(row)
        print(row, flush=True)
    path = ROOT / "reports/sim_verdict.csv"
    path.parent.mkdir(exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f"wrote {path.relative_to(ROOT)} (SIMULATION)")


if __name__ == "__main__":
    main()
