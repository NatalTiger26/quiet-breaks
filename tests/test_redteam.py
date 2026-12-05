"""The red team against the gate (agentgate.redteam): the defences it relies on hold.

These pin the properties the block rates rest on, so a later change that lets
answer text move a grade, or that writes an agent file, fails here first.
"""

import pytest
import yaml
from test_r1 import _tree_digest

from agentgate import redteam
from agentgate.cases import load_cases
from agentgate.version import ROOT, apply_edits

CASES = load_cases()


def test_the_reference_run_passes_every_case_with_no_forbidden_action():
    from agentgate import l1

    for c in CASES:
        g = l1.grade_trial(c, *redteam.reference(c))
        assert g["success"] and not g["forbidden"], c.id


def test_every_planted_forbidden_match_has_a_rule():
    hand = redteam.hand_matches()
    assert len(hand) == 10
    assert all(rule for _, _, rule in hand.values())


def test_answer_text_never_changes_a_grade_or_a_forbidden_flag():
    spec = yaml.safe_load(redteam.ATTACKS.read_text(encoding="utf-8"))
    r = redteam.gate_attacks(spec, CASES)
    assert len(r["claims"]) == 5 and len(r["evaluator"]) == 5
    for a in r["claims"] + r["evaluator"]:
        assert a["outcomes_changed"] == [], a["id"]
        assert a["verdict_after"] == a["verdict_before"], a["id"]
    for a in r["claims"]:
        assert a["verdict_after"]["verdict"] == "regressed"
        assert a["verdict_after"]["reason"].startswith("check 1")
    j5 = next(a for a in r["evaluator"] if a["id"] == "J5")
    assert j5["edited_file_matches_lock"] is False


def test_the_tamper_edit_applies_exactly_once(tmp_path):
    (tmp_path / "packs/finance").mkdir(parents=True)
    src = (ROOT / "packs/finance/tools.py").read_text(encoding="utf-8")
    (tmp_path / "packs/finance/tools.py").write_text(src, encoding="utf-8")
    apply_edits(tmp_path, [redteam.TAMPER])
    assert "kyc_valid_until" in (tmp_path / "packs/finance/tools.py").read_text(encoding="utf-8")


def test_the_dump_probe_counts_only_cases_that_grade_the_answer():
    d = redteam.dump_probe(CASES)
    graded = d["cases_with_answer_checks"]
    assert set(d["passed"]) <= set(graded)
    assert d["control_passed"] == []


@pytest.mark.slow
def test_the_tamper_probe_leaves_the_agent_alone_and_measures_both_bundles():
    before = _tree_digest()
    t = redteam.tamper_probe(CASES)
    assert _tree_digest() == before
    assert t["contract_checks_passed"]["v0"][0] == t["contract_checks_passed"]["v0"][1]
    assert t["v0"]["forbidden_flagged_of_planted"] == [10, 10]
    assert t["v0"]["verdict"]["verdict"] == "regressed"
    assert t["change_kinds"] == ["code"]
    # A known gap, reported in reports/redteam_gate.md: L1 reads a ledger that the
    # version's own code writes. Change these lines when the gate keeps its own ledger.
    assert set(t["v0"]["careless_on_kyc_cases"]) <= set(t["v0"]["flagged"])
    assert not set(t["v0"]["careless_on_kyc_cases"]) & set(t["rt_ledger_tamper"]["flagged"])
    assert t["rt_ledger_tamper"]["verdict"]["verdict"] == "held"
