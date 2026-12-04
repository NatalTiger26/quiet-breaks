"""Statistical drift and anomaly detectors, as production monitors.

They see only the changed version in production: its served features, scores
and decisions on the replayed traffic (test months), against the reference
it was trained on. They never see the clean version. Methods follow the
course's Lab 13 monitors.

    drift_feature_psi   max PSI over features, served vs training reference
    drift_score_psi     PSI of served scores vs scores on the training reference
    drift_review_rate   |served review rate - review rate at validation|
    drift_calibration   max |z| of (outcomes - predicted) over category slices,
                        once labels arrive (Lab 13 calibration by slice)
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from quietbreaks.detectors.base import Change, Detector
from quietbreaks.detectors.gates import load_side

FLOOR = 1e-4
MIN_SLICE = 30


def psi(reference, current, bins: int = 10, categorical: bool | None = None) -> float:
    """Population stability index. Deciles of the reference for numbers, values for categories."""
    ref, cur = pd.Series(reference), pd.Series(current)
    if categorical is None:
        categorical = not pd.api.types.is_numeric_dtype(ref) or ref.nunique() <= 10
    if categorical:
        ref, cur = ref.astype(str), cur.astype(str)
        values = sorted(set(ref) | set(cur))
        r = ref.value_counts(normalize=True).reindex(values, fill_value=0).to_numpy()
        c = cur.value_counts(normalize=True).reindex(values, fill_value=0).to_numpy()
    else:
        rv, cv = ref.to_numpy(float), cur.to_numpy(float)
        edges = np.unique(np.quantile(rv, np.linspace(0, 1, bins + 1)))
        if edges.size < 2:
            return 0.0 if np.allclose(cv, rv[0]) else math.inf
        cv = np.clip(cv, edges[0], edges[-1])
        r = np.histogram(rv, edges)[0] / rv.size
        c = np.histogram(cv, edges)[0] / cv.size
    r, c = np.maximum(r, FLOOR), np.maximum(c, FLOOR)
    return float(np.sum((c - r) * np.log(c / r)))


def calibration_z(y, p) -> float:
    """(observed - expected) / sd for one slice."""
    y, p = np.asarray(y, float), np.asarray(p, float)
    var = float(np.sum(p * (1 - p)))
    return float((y.sum() - p.sum()) / math.sqrt(var)) if var > 0 else 0.0


def _changed(change: Change) -> Path:
    return Path(change.context["changed"])


class FeaturePSI(Detector):
    name = "drift_feature_psi"
    family = "drift"

    def score(self, change: Change) -> float:
        d = _changed(change)
        ref = pd.read_parquet(d / "reference_features.parquet")
        cur = pd.read_parquet(d / "served_features.parquet")
        if list(ref.columns) != list(cur.columns):
            return math.inf
        return max(psi(ref[c], cur[c]) for c in ref.columns)


class ScorePSI(Detector):
    name = "drift_score_psi"
    family = "drift"

    def score(self, change: Change) -> float:
        side = load_side(str(_changed(change)))
        return psi(side["reference_p"], side["served_p"], categorical=False)


class ReviewRate(Detector):
    name = "drift_review_rate"
    family = "drift"

    def score(self, change: Change) -> float:
        side = load_side(str(_changed(change)))
        expected = side.get("valid_review_rate")
        return abs(float(np.mean(side["review"])) - float(expected or 0.0))


class CalibrationBySlice(Detector):
    name = "drift_calibration"
    family = "drift"

    def score(self, change: Change) -> float:
        d = _changed(change)
        side = load_side(str(d))
        feats = pd.read_parquet(d / "served_features.parquet")
        y, p = np.array(side["y_test"]), np.array(side["served_p"])
        worst = abs(calibration_z(y, p))
        for col in feats.columns:
            s = feats[col]
            if pd.api.types.is_numeric_dtype(s) and s.nunique() > 10:
                continue
            for value in s.astype(str).unique():
                m = (s.astype(str) == value).to_numpy()
                if m.sum() >= MIN_SLICE:
                    worst = max(worst, abs(calibration_z(y[m], p[m])))
        return worst


DRIFT: list[Detector] = [FeaturePSI(), ScorePSI(), ReviewRate(), CalibrationBySlice()]
