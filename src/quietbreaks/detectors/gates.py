"""Production gates from the course, wired as detectors.

Each gate reads the run directories the harness writes for the clean version
and the changed version (`change.context["clean"]` and `["changed"]`, see
quietbreaks.sabotage.harm.ensure_run). A gate only uses what that gate would
see in a real deployment:

    gate_fingerprint  CI     did the offline prediction fingerprint change? (Lab 8)
    gate_eval_rupee   CI     rise in offline cost per case on the holdout (Lab 12 gate)
    gate_skew         CI     share of rows where training-path and serving-path
                             features disagree, within the changed version (Lab 11)
    gate_shadow       canary share of served decisions that differ from the old
                             version on the same traffic (Lab 12 canary)
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from quietbreaks.detectors.base import Change, Detector


@cache
def load_side(run_dir: str) -> dict:
    return json.loads((Path(run_dir) / "side.json").read_text())


def _sides(change: Change) -> tuple[dict, dict]:
    try:
        return load_side(str(change.context["clean"])), load_side(str(change.context["changed"]))
    except KeyError as e:
        raise ValueError(f"{change.id}: gates need run context, see harness.attach_runs") from e


# Cost metrics of fixed policies, reported next to the model's own cost.
BASELINE_POLICIES = ("approve_all", "review_all", "no_action")


def offline_cost(metrics: dict) -> float:
    """The model's offline cost per case, whatever the testbed calls a case."""
    keys = [
        k
        for k in metrics
        if k.startswith("cost_per_") and not any(b in k for b in BASELINE_POLICIES)
    ]
    if len(keys) != 1:
        raise KeyError(f"expected one model cost metric, found {keys}")
    return float(metrics[keys[0]])


def rows_disagreeing(a: pd.DataFrame, b: pd.DataFrame, tol: float = 1e-9) -> float:
    """Share of rows where any column differs between two feature tables."""
    if list(a.columns) != list(b.columns) or len(a) != len(b):
        return 1.0
    differs = np.zeros(len(a), dtype=bool)
    for col in a.columns:
        x, y = a[col], b[col]
        if not pd.api.types.is_numeric_dtype(x) or not pd.api.types.is_numeric_dtype(y):
            differs |= x.astype(str).to_numpy() != y.astype(str).to_numpy()
        else:
            xv, yv = x.to_numpy(float), y.to_numpy(float)
            differs |= ~np.isclose(xv, yv, rtol=0, atol=tol, equal_nan=True)
    return float(differs.mean())


class FingerprintGate(Detector):
    name = "gate_fingerprint"
    family = "gate"

    def score(self, change: Change) -> float:
        clean, changed = _sides(change)
        return float(clean["offline_fingerprint"] != changed["offline_fingerprint"])


class RupeeEvalGate(Detector):
    name = "gate_eval_rupee"
    family = "gate"

    def score(self, change: Change) -> float:
        clean, changed = _sides(change)
        return offline_cost(changed["offline_metrics"]) - offline_cost(clean["offline_metrics"])


class SkewGate(Detector):
    name = "gate_skew"
    family = "gate"

    def score(self, change: Change) -> float:
        d = Path(change.context["changed"])
        return rows_disagreeing(
            pd.read_parquet(d / "training_features.parquet"),
            pd.read_parquet(d / "served_features.parquet"),
        )


class ShadowGate(Detector):
    name = "gate_shadow"
    family = "gate"

    def score(self, change: Change) -> float:
        clean, changed = _sides(change)
        a, b = np.array(clean["review"]), np.array(changed["review"])
        return float((a != b).mean())


GATES: list[Detector] = [FingerprintGate(), RupeeEvalGate(), SkewGate(), ShadowGate()]
