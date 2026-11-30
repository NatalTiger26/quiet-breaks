"""Harm-weighted detection: rupees of harm prevented, not just sabotages counted."""

from __future__ import annotations

import numpy as np


def harm_caught(flagged, harm_inr) -> float:
    """Total rupee harm of the sabotages a detector flagged."""
    f, h = np.asarray(flagged, bool), np.asarray(harm_inr, float)
    return float(h[f].sum())


def harm_recall(flagged, harm_inr) -> float:
    """Share of total rupee harm that the flagged sabotages account for."""
    h = np.asarray(harm_inr, float)
    total = h.sum()
    return float("nan") if total == 0 else harm_caught(flagged, h) / float(total)
