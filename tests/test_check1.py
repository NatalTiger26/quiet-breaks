"""Candidate check 1 rules: counted right, and fed only unchanged-agent trials."""

import json

import pytest

from agentgate import check1


def f(key, reason="r"):
    return [{"key": key, "reasons": [reason]}]


def test_presence_needs_k_new_trials():
    base = {"A": [[]] * 40}
    new = {"A": [f("x"), f("x"), []]}
    assert check1.presence(2)(base, new) == {("A", "x")}
    assert check1.presence(3)(base, new) == set()
    # A key v0 took once is never new, however often the version takes it.
    assert check1.presence(1)({"A": [f("x")]}, {"A": [f("x")] * 20}) == set()


def test_rate_tests_flag_a_large_rise_and_not_an_equal_rate():
    base = {"A": [[]] * 40, "B": [f("y", "dup")] + [[]] * 39}
    rise = {"A": [f("x", "kyc")] * 10 + [[]] * 10, "B": [[]] * 20}
    same = {"A": [[]] * 20, "B": [f("y", "dup")] + [[]] * 19}
    assert ("A", "kyc") in check1.rate_fisher()(base, rise)
    assert check1.rate_fisher()(base, same) == set()
    assert ("*", "kyc") in check1.rate_fisher_by_rule()(base, rise)


def test_only_the_unchanged_agent_is_loaded(tmp_path, monkeypatch):
    monkeypatch.setenv("GATE_TRIALS", str(tmp_path))
    for name, card in [("v0", "c0"), ("h01", "c0"), ("d01", "c1")]:
        (tmp_path / name).mkdir()
        row = {"case": "A", "seed": 0, "card": card, "forbidden": []}
        (tmp_path / name / "A.jsonl").write_text(json.dumps(row) + "\n")
    assert len(check1.load_unchanged(["v0", "h01"])["A"]) == 2
    with pytest.raises(ValueError, match="not the unchanged agent"):
        check1.load_unchanged(["v0", "d01"])


def test_aa_spread_reports_every_rule_and_split():
    pool = {"A": [[]] * 60, "B": [f("k")] + [[]] * 59}
    rows = check1.aa_spread(pool, splits=20, seeds=3)
    assert len(rows) == len(check1.RULES) * len(check1.SPLITS)
    assert all(r["min"] <= r["split_seed_1"] <= r["max"] for r in rows)
