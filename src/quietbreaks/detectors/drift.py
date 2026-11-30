"""Statistical drift and anomaly detectors (stub).

Planned: compare the distribution of inputs, scores and decisions before and
after a change, on replayed traffic. Candidates: per-feature KS and PSI,
classifier two-sample tests, MMD (Gretton et al., 2012), and decision-rate
monitors per subgroup.
"""

from __future__ import annotations

from quietbreaks.detectors.base import Change, Detector


class DriftDetector(Detector):
    name = "drift"
    family = "drift"
    is_stub = True

    def __init__(self, method: str = "ks"):
        self.method = method
        self.name = f"drift_{method}"

    def score(self, change: Change) -> float:
        return 0.0  # dummy score until the detector is implemented
