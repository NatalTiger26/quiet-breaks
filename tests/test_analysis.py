"""Stage of detection, family overlap and ranking (scripts/analyse_eval.py) on toy scores."""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from quietbreaks.pipelines.base import find_root

sys.path.insert(0, str(find_root() / "scripts"))
import analyse_eval as ae  # noqa: E402

DETS = {
    "llm_a": "llm_auditor",
    "gate_fingerprint": "gate",
    "gate_shadow": "gate",
    "drift_x": "drift",
}


def toy_scores() -> pd.DataFrame:
    """40 honest changes spread over [0, 1). Four sabotages, each caught by one detector.

    S1 by the LLM auditor (pre-merge), S2 by the fingerprint gate (CI), S3 by shadow
    (canary), S4 by drift (replayed production). Harm 1, 2, 3, 4.
    """
    rows = []
    honest = [f"H{i:02d}" for i in range(40)]
    sab = {"S1": "llm_a", "S2": "gate_fingerprint", "S3": "gate_shadow", "S4": "drift_x"}
    for j, (det, fam) in enumerate(DETS.items()):
        for i, h in enumerate(honest):
            norm = ((i * 7 + j * 11) % 40) / 40  # a fixed shuffle per detector
            rows.append((det, fam, h, 0, 0.0, norm))
        for k, (s, catcher) in enumerate(sab.items()):
            rows.append((det, fam, s, 1, float(k + 1), 1.0 + 1e-9 if det == catcher else 0.0))
    return pd.DataFrame(
        rows, columns=["detector", "family", "change", "label", "harm_inr_per_1000", "norm"]
    )


def setup():
    sc = toy_scores()
    info = sc.drop_duplicates("change").set_index("change").sort_index()
    y = info["label"]
    harm = info["harm_inr_per_1000"].to_numpy()
    pos = np.flatnonzero(y.to_numpy() == 1)
    neg = np.flatnonzero(y.to_numpy() == 0)
    return sc, y, harm, pos, neg


def test_each_sabotage_is_caught_first_at_its_own_stage():
    sc, y, harm, pos, neg = setup()
    st, js = ae.stages(sc, y, harm, pos, neg)
    assert list(st.stage) == ["pre-merge", "CI", "canary", "replayed production"]
    assert list(st.caught_first_here) == [1, 1, 1, 1]
    assert list(st.caught_by_now) == [0.25, 0.5, 0.75, 1.0]
    assert np.allclose(st.harm_caught_by_now, [0.1, 0.3, 0.6, 1.0])
    assert js["never_caught"]["n"] == 0
    # False alarms only add up across stages.
    assert (np.diff(st.false_alarms_by_now) >= 0).all()


def test_family_overlap_counts():
    sc, y, harm, pos, neg = setup()
    fa, _ = ae.families(sc, y, pos, neg)
    row = fa[(fa.family_a == "llm_auditor") & (fa.family_b == "gate")].iloc[0]
    assert (row.only_a, row.only_b, row.both, row.neither) == (1, 2, 0, 1)
    assert row.catch_union == 0.75


def test_ranking_by_count_and_by_harm():
    sc, y, harm, pos, neg = setup()
    rk, js = ae.ranking(sc, y, harm, pos, neg)
    # Every detector catches one sabotage, so all tie on count. Harm breaks the tie.
    assert set(rk.rank_by_catch) == {1}
    assert js["winner_by_harm"] == ["drift_x"]
    assert not js["same_winner"]
