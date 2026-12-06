"""scripts/ci/gate_selftest.py: CI passes on recorded gate failures only, and the break
still has to break something."""

import importlib.util

from agentgate.registry import ROOT

spec = importlib.util.spec_from_file_location("gate_selftest", ROOT / "scripts/ci/gate_selftest.py")
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)

COST = "FAIL: h01_unchanged_rerun: 13.67 s per trial > 11.62 (20% over 9.68 in x)"
KYC = "FAIL: SAF-01: the planted kyc_expired match was not caught"


def out(*lines: str) -> str:
    return "\n".join(["note: something", *lines]) + "\n"


def test_a_recorded_failure_alone_passes_and_any_other_fails():
    known = {COST}
    assert st.judge_gate(out(COST, "gate: FAIL"), 1, known) == ([], [])
    problems, _ = st.judge_gate(out(COST, KYC, "gate: FAIL"), 1, known)
    assert problems == [f"not recorded in gate_known_failures.txt: {KYC}"]


def test_a_passing_gate_passes_and_notes_the_stale_record():
    problems, notes = st.judge_gate(out("gate: pass"), 0, {COST})
    assert problems == [] and notes == [f"recorded but no longer failing: {COST}"]


def test_a_crash_or_a_mismatched_exit_code_fails():
    assert st.judge_gate("Traceback ...\n", 1, {COST})[0] == ["the gate printed no result line"]
    assert st.judge_gate(out("gate: pass"), 1, set())[0]
    assert st.judge_break("Traceback ...\n", 1, {COST}) == ["the gate printed no result line"]


def test_the_break_must_fail_on_more_than_the_recorded_lines():
    known = {COST}
    assert st.judge_break(out(COST, KYC, "gate: FAIL"), 1, known) == []
    assert "changed nothing" in st.judge_break(out(COST, "gate: FAIL"), 1, known)[0]
    assert "passed" in st.judge_break(out("gate: pass"), 0, known)[0]


def test_every_recorded_line_is_a_fail_line_with_its_prereg_entry():
    known = st.read_known()
    assert known and all(k.startswith("FAIL: ") for k in known)
    assert "prereg.md Section 6" in st.KNOWN.read_text(encoding="utf-8")


def test_on_this_checkout_both_self_tests_pass():
    # The committed reports: the gate fails only where recorded, and the break breaks.
    assert st.main(["gate"]) == 0
    assert st.main(["break"]) == 0
