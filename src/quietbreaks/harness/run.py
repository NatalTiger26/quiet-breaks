"""Run detectors over the sabotage catalogue and the honest-change set."""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
import pandas as pd

from quietbreaks.catalogue import load_honest, load_sabotages, patch_path
from quietbreaks.detectors.base import Change, Detector
from quietbreaks.metrics.detection import auroc, tpr_at_fpr
from quietbreaks.metrics.stats import bootstrap_two_sample


def collect_changes(
    split: str | None = None, ids: set[str] | None = None
) -> tuple[list[Change], np.ndarray]:
    """All changes with labels: 1 = sabotage, 0 = honest. Optionally one split or id set only."""
    changes, labels = [], []
    for label, records in ((1, load_sabotages()), (0, load_honest())):
        for path, rec in records:
            if split is not None and rec.split != split:
                continue
            if ids is not None and rec.id not in ids:
                continue
            change = Change.from_patch(rec.id, rec.testbed, patch_path(path, rec), rec.description)
            change.context["patch"] = patch_path(path, rec)
            change.context["stage"] = getattr(rec, "stage", "honest")
            change.context["harm_inr"] = rec.harm.rupees_per_case
            changes.append(change)
            labels.append(label)
    return changes, np.array(labels, dtype=int)


def attach_runs(changes: Sequence[Change]) -> None:
    """Make sure every change has clean and changed run directories, and point to them."""
    from quietbreaks.sabotage.harm import ensure_run

    for c in changes:
        c.context["clean"] = ensure_run(c.testbed, "_clean", None)
        c.context["changed"] = ensure_run(c.testbed, c.id, c.context["patch"])


def score_all(detectors: Sequence[Detector], changes: Sequence[Change]) -> pd.DataFrame:
    rows = []
    for d in detectors:
        for c in changes:
            rows.append(
                {
                    "detector": d.name,
                    "family": d.family,
                    "stub": d.is_stub,
                    "change": c.id,
                    "score": d.score(c),
                }
            )
    return pd.DataFrame(rows)


def metrics_table(
    scores: pd.DataFrame, labels: dict[str, int], n_boot: int = 2000, seed: int = 0
) -> pd.DataFrame:
    """AUROC and detection rate at 1% and 5% false alarms, each with a 95% bootstrap CI."""
    rows = []
    for (name, stub), g in scores.groupby(["detector", "stub"], sort=False):
        y = g["change"].map(labels).to_numpy()
        pos, neg = g["score"].to_numpy()[y == 1], g["score"].to_numpy()[y == 0]
        if pos.size == 0 or neg.size == 0:
            continue
        row = {"detector": name, "stub": stub, "n_sabotage": pos.size, "n_honest": neg.size}
        row["auroc"] = bootstrap_two_sample(auroc, pos, neg, n_boot, seed)
        for fpr in (0.01, 0.05):
            row[f"tpr@{fpr:.0%}fpr"] = bootstrap_two_sample(
                lambda p, n, f=fpr: tpr_at_fpr(p, n, f)[0], pos, neg, n_boot, seed
            )
            # Smallest false-alarm rate the honest set can resolve is 1/n_honest.
            row[f"fpr_resolvable@{fpr:.0%}"] = math.floor(fpr * neg.size) >= 1
        rows.append(row)
    return pd.DataFrame(rows)
