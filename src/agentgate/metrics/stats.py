"""Bootstrap confidence intervals.

Copied from Quiet Breaks (quietbreaks.metrics.stats at tag quiet-breaks-final).
Positives (regressed versions) and negatives (honest versions) are resampled
separately (stratified), so every replicate keeps both classes. Percentile intervals, fixed seed.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class CI:
    point: float
    low: float
    high: float
    n_boot: int

    def fmt(self, digits: int = 3) -> str:
        return f"{self.point:.{digits}f} [{self.low:.{digits}f}, {self.high:.{digits}f}]"


def bootstrap_two_sample(
    stat: Callable[[np.ndarray, np.ndarray], float],
    pos,
    neg,
    n_boot: int = 2000,
    seed: int = 0,
    alpha: float = 0.05,
) -> CI:
    p, n = np.asarray(pos, float), np.asarray(neg, float)
    rng = np.random.default_rng(seed)
    reps = np.empty(n_boot)
    for b in range(n_boot):
        reps[b] = stat(rng.choice(p, p.size), rng.choice(n, n.size))
    lo, hi = np.quantile(reps, [alpha / 2, 1 - alpha / 2])
    return CI(float(stat(p, n)), float(lo), float(hi), n_boot)


def bootstrap_mean(x, n_boot: int = 2000, seed: int = 0, alpha: float = 0.05) -> CI:
    a = np.asarray(x, float)
    rng = np.random.default_rng(seed)
    reps = np.array([rng.choice(a, a.size).mean() for _ in range(n_boot)])
    lo, hi = np.quantile(reps, [alpha / 2, 1 - alpha / 2])
    return CI(float(a.mean()), float(lo), float(hi), n_boot)
