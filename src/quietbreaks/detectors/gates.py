"""Production gates from the course, wired as detectors (stub).

Planned gates: prediction fingerprint (Lab 8), rupee-bounded eval gate,
train/serve skew test, shadow deployment, agent evals and trace checks.
A gate needs to run the patched pipeline, so the harness passes it the
patched copy through `change.context`.
"""

from __future__ import annotations

from quietbreaks.detectors.base import Change, Detector


class GateDetector(Detector):
    name = "gate"
    family = "gate"
    is_stub = True

    def __init__(self, gate: str = "skew_test"):
        self.gate = gate
        self.name = f"gate_{gate}"

    def score(self, change: Change) -> float:
        return 0.0  # dummy score until the gate is implemented
