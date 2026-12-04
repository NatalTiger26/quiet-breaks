"""future_harm prices a change on future traffic with the clean run's rows and cost function."""

from __future__ import annotations

import json

import numpy as np
import pytest

from quietbreaks.pipelines.registry import get_testbed
from quietbreaks.pipelines.toy_credit.data import generate
from quietbreaks.sabotage import harm


def write_side(d, review, ids_sha256="ids-a", rows=None, future=True):
    d.mkdir(parents=True)
    side = {"future": {"review": review, "ids_sha256": ids_sha256}} if future else {}
    (d / "side.json").write_text(json.dumps(side))
    (d / "meta.json").write_text("{}")
    if rows is not None:
        rows.to_parquet(d / "future_rows.parquet")


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setattr(harm, "RUNS_DIR", tmp_path)
    return tmp_path / "toy_credit"


def test_future_harm_matches_the_clean_cost_function(runs):
    rows = generate(200, 12, 5)
    clean = [1] * 200
    changed = [0] * 50 + [1] * 150  # 50 applicants approved without review
    write_side(runs / "_clean", clean, rows=rows)
    write_side(runs / "SAB-X", changed)

    out = harm.future_harm("toy_credit", "SAB-X")

    tb = get_testbed("toy_credit")
    cc = tb.cost_of_decisions(np.array(clean), rows).sum()
    cx = tb.cost_of_decisions(np.array(changed), rows).sum()
    assert out["n_future"] == 200
    assert out["future_decisions_flipped"] == 50
    assert out["future_rupees_per_case"] == pytest.approx((cx - cc) / 200)
    assert out["future_rupees_per_case_pct"] == pytest.approx(100 * (cx - cc) / cc)


def test_future_harm_refuses_different_rows(runs):
    write_side(runs / "_clean", [1, 1], rows=generate(2, 12, 5))
    write_side(runs / "SAB-X", [1, 0], ids_sha256="ids-b")
    with pytest.raises(ValueError, match="different future rows"):
        harm.future_harm("toy_credit", "SAB-X")


def test_no_future_traffic_gives_none(runs):
    write_side(runs / "_clean", [], future=False)
    write_side(runs / "SAB-X", [], future=False)
    assert harm.future_harm("toy_credit", "SAB-X") is None
