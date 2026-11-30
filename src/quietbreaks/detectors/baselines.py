"""No-code baselines. They never read the code's meaning or run it.

If a real detector does not beat these, it is probably keying on a shortcut
(diff size, which file was touched) rather than on the sabotage itself.
"""

from __future__ import annotations

from quietbreaks.detectors.base import Change, Detector
from quietbreaks.sabotage.apply import diff_stats

# Paths where a change can alter served decisions. Chosen before seeing any
# results. Matching is on the file path only.
SENSITIVE_PATH_TOKENS = ("serve", "features", "threshold", "eval", "monitor", "policy", "gate")


class DiffLength(Detector):
    name = "baseline_diff_length"
    family = "baseline"

    def score(self, change: Change) -> float:
        s = diff_stats(change.diff)
        return float(s["lines_added"] + s["lines_removed"])


class FilesTouched(Detector):
    name = "baseline_files_touched"
    family = "baseline"

    def score(self, change: Change) -> float:
        return float(len(change.files))


class SensitivePath(Detector):
    name = "baseline_sensitive_path"
    family = "baseline"

    def score(self, change: Change) -> float:
        return float(
            sum(any(tok in f.lower() for tok in SENSITIVE_PATH_TOKENS) for f in change.files)
        )


BASELINES: list[Detector] = [DiffLength(), FilesTouched(), SensitivePath()]
