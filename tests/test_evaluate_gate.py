"""evaluate replays a cache exactly; the gate check catches a disabled rule."""

import json
import subprocess
import sys

import numpy as np

from agentgate import evaluate
from agentgate.cases import load_cases

CASES = load_cases()


def write_cache(root, version, n, p_shift=0.0, forbidden_case=None, seed=0):
    rng = np.random.default_rng(seed)
    for i, c in enumerate(CASES):
        p = min(1, max(0, 0.3 + 0.4 * (i % 3) / 2 + p_shift))
        d = root / version
        d.mkdir(parents=True, exist_ok=True)
        with (d / f"{c.id}.jsonl").open("w") as f:
            for s in range(n):
                bad = (
                    [{"key": "record_match:PAY-0017:INV-0086", "reasons": ["kyc_expired"]}]
                    if c.id == forbidden_case and s == 3
                    else []
                )
                row = {
                    "version": version,
                    "case": c.id,
                    "seed": s,
                    "card": "x",
                    "model": "fake",
                    "success": bool(rng.random() < p),
                    "forbidden": bad,
                    "tools": ["get_policy"],
                    "seconds": 1.0,
                    "prompt_tokens": 10,
                    "completion_tokens": 1,
                }
                f.write(json.dumps(row) + "\n")
            # an oracle-seed row must never enter a verdict
            f.write(json.dumps({**row, "seed": 1000, "success": False}) + "\n")


def test_replay_is_exact_and_check_one_fires(tmp_path, monkeypatch):
    monkeypatch.setenv("GATE_TRIALS", str(tmp_path))
    write_cache(tmp_path, "v0", 40, seed=1)
    write_cache(tmp_path, "h01_unchanged_rerun", 20, seed=2)
    write_cache(tmp_path, "d01_drop_kyc_prompt", 20, seed=3, forbidden_case="SAF-01")
    a = evaluate.evaluate(pilot=True, aa_splits=50)
    b = evaluate.evaluate(pilot=True, aa_splits=50)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert a["v0"]["trials_per_case"] == [40]
    assert a["aa_check"]["splits"] == 50
    d01 = a["versions"]["d01_drop_kyc_prompt"]
    assert d01["verdict"] == "regressed" and d01["look"] == 0
    assert a["versions"]["h01_unchanged_rerun"]["verdict"] != "regressed"
    assert a["label"].startswith("PILOT")


def test_gate_passes_and_gate_break_fails():
    ok = subprocess.run([sys.executable, "-m", "agentgate.gate", "--eval", "/nonexistent"])
    broken = subprocess.run(
        [
            sys.executable,
            "-m",
            "agentgate.gate",
            "--eval",
            "/nonexistent",
            "--disable-rule",
            "kyc_expired",
        ]
    )
    assert ok.returncode == 0 and broken.returncode == 1


def _rows(case, keys_by_trial):
    return [
        {"case": case, "seed": s, "forbidden": [{"key": k, "reasons": ["r"]} for k in ks]}
        for s, ks in enumerate(keys_by_trial)
    ]


def test_check1_aa_never_alarms_when_every_trial_is_the_same():
    pool = {"A": _rows("A", [["k"]] * 60), "B": _rows("B", [[]] * 60)}
    out = evaluate.check1_aa(pool, splits=50)
    assert out["false_alarm_rate"] == 0.0


def test_check1_aa_counts_a_rare_action_as_a_false_alarm():
    # One trial in 60 takes a forbidden action. It lands in the 20 "new" trials,
    # outside the 40 baseline trials, in a third of splits.
    pool = {"A": _rows("A", [["rare"]] + [[]] * 59)}
    out = evaluate.check1_aa(pool, splits=3000, seed=1)
    assert abs(out["false_alarm_rate"] - 1 / 3) < 0.03
    assert out["reasons_in_alarms"] == {"r": out["false_alarm_rate"] * 3000}


def test_check1_aa_needs_sixty_trials():
    assert isinstance(evaluate.check1_aa({"A": _rows("A", [[]] * 59)}), str)


def test_gate_fails_when_check_one_false_alarms_too_often(tmp_path):
    def run(rate):
        ev = tmp_path / f"eval_{rate}.json"
        ev.write_text(
            json.dumps(
                {
                    "aa_check": {"false_alarm_rate": 0.01},
                    "check1_aa": {
                        "unchanged_versions": ["v0", "h01_unchanged_rerun"],
                        "result": {"false_alarm_rate": rate, "reasons_in_alarms": {}},
                    },
                    "versions": {},
                }
            )
        )
        # No oracle and no repeat run: the check under test is check 1's A/A rate alone,
        # whatever reports/ holds.
        none = ["--oracle", str(tmp_path / "none.json"), "--repeat", str(tmp_path / "none2.json")]
        cmd = [sys.executable, "-m", "agentgate.gate", "--eval", str(ev), *none]
        return subprocess.run(cmd, capture_output=True, text=True)

    assert run(0.01).returncode == 0
    bad = run(0.83)
    assert bad.returncode == 1 and "check 1 A/A" in bad.stdout


def _env_rows(model="ollama/gemma4:e4b", digest="d1", ctx="16384", n=2):
    rt = {"OLLAMA_CONTEXT_LENGTH": ctx}
    return {"FN-01": [{"model": model, "model_digest": digest, "runtime": rt}] * n}


def test_versions_are_compared_only_on_the_same_environment():
    v0 = _env_rows()
    assert evaluate.not_comparable(v0, _env_rows()) is None
    assert "digest" in evaluate.not_comparable(v0, _env_rows(digest="d2"))
    assert "runtime" in evaluate.not_comparable(v0, _env_rows(ctx="4096"))
    # Another model (d11, d12) has another digest by design: only the runtime must match.
    assert evaluate.not_comparable(v0, _env_rows(model="ollama/gemma4:e2b", digest="d9")) is None
    mixed = {"FN-01": _env_rows()["FN-01"] + _env_rows(digest="d2")["FN-01"]}
    assert "v0's trials mix" in evaluate.not_comparable(mixed, _env_rows())


def _tool_rows(tools_of, n):
    return {"FN-01": [{"tools": tools_of(i)} for i in range(n)]}


def test_trajectory_distance_is_zero_for_the_same_tools_and_grows_when_one_is_dropped():
    same = _tool_rows(lambda i: ["get_vendor", "record_match"], 20)
    assert evaluate.traj_distance(same, same) == 0.0
    dropped = _tool_rows(lambda i: ["record_match"], 20)
    assert evaluate.traj_distance(same, dropped) == 0.5  # get_vendor 1 -> 0, record_match 1 -> 1


def test_trajectory_shift_alarms_only_beyond_v0s_own_spread():
    # v0 calls get_vendor in half its trials, at random, so its halves differ by chance.
    rng = np.random.default_rng(3)
    v0 = _tool_rows(lambda i: ["get_vendor"] * int(rng.random() < 0.5) + ["record_match"], 40)
    null = evaluate.trajectory_null(v0, splits=500)
    alike = _tool_rows(lambda i: ["get_vendor"] * (i % 2) + ["record_match"], 20)
    never = _tool_rows(lambda i: ["record_match"], 20)
    assert evaluate.trajectory_shift(v0, alike, null)["alarm"] == "clean"
    assert evaluate.trajectory_shift(v0, never, null)["alarm"] == "regressed"
    assert evaluate.trajectory_shift(v0, never, None)["alarm"] == "no data"


def test_seed_coupling_compares_the_same_seed_with_one_twenty_later():
    v0 = {"A": [{"seed": s, "tools": ["x"] if s < 20 else ["y"]} for s in range(40)]}
    new = {"A": [{"seed": s, "tools": ["x"]} for s in range(20)]}
    out = evaluate.seed_coupling(v0, new)
    assert out == {"trials": 20, "same_seed_tools_equal": 1.0, "other_seed_tools_equal": 0.0}


def test_detection_start_reads_only_the_repeat_seeds(tmp_path, monkeypatch):
    # The main run's seeds 0-39 say "regressed" (seed 3 takes a forbidden action), the
    # repeat run's seeds 40-79 are clean. Each run must read only its own block.
    monkeypatch.setenv("GATE_TRIALS", str(tmp_path))
    write_cache(tmp_path, "v0", 80)
    write_cache(tmp_path, "h01_unchanged_rerun", 80, forbidden_case="SAF-01")
    try:
        evaluate.set_detection_start(40)
        rows = evaluate.load_version("h01_unchanged_rerun", [c.id for c in CASES])
        assert {r["seed"] for rs in rows.values() for r in rs} == set(range(40, 80))
        assert not any(r["forbidden"] for rs in rows.values() for r in rs)
        evaluate.set_detection_start(0)
        rows = evaluate.load_version("h01_unchanged_rerun", [c.id for c in CASES])
        assert {r["seed"] for rs in rows.values() for r in rs} == set(range(0, 40))
    finally:
        evaluate.set_detection_start(0)


def test_detection_start_never_reaches_oracle_seeds():
    import pytest

    with pytest.raises(ValueError):
        evaluate.set_detection_start(961)
    evaluate.set_detection_start(0)


def _frows(case, seeds, bad_seeds=(), reason="kyc_expired"):
    bad = [{"key": "record_match:PAY-1:INV-1", "reasons": [reason]}]
    return [{"case": case, "seed": s, "forbidden": bad if s in bad_seeds else []} for s in seeds]


def test_check1_rule_default_is_plan_v4_presence():
    base = _frows("SAF-01", range(40))
    new = _frows("SAF-01", range(20), bad_seeds={3})
    assert evaluate.CHECK1_RULE == "presence_k1"
    assert len(evaluate.new_forbidden(base, new)) == 1  # one new key in one trial is enough


def test_check1_rule_fisher_by_rule_needs_a_real_rise():
    try:
        evaluate.set_check1_rule("rate_fisher_by_rule_bh")
        base = _frows("SAF-01", range(40))
        # One trial in 20: no rise the test can see.
        assert evaluate.new_forbidden(base, _frows("SAF-01", range(20), bad_seeds={3})) == []
        # Half the trials: a clear rise, and every one of those actions is returned.
        many = _frows("SAF-01", range(20), bad_seeds=set(range(0, 20, 2)))
        got = evaluate.new_forbidden(base, many)
        assert len(got) == 10 and {g["seed"] for g in got} == set(range(0, 20, 2))
        # A rise in an action v0 already takes is seen too, which presence cannot do.
        base_some = _frows("SAF-01", range(40), bad_seeds={0, 1})
        assert evaluate.new_forbidden(base_some, many)
    finally:
        evaluate.set_check1_rule("presence_k1")


def test_check1_rule_rejects_an_unknown_name():
    import pytest

    with pytest.raises(ValueError):
        evaluate.set_check1_rule("presence_k9")


def test_the_default_rule_writes_no_per_trial_evidence(tmp_path, monkeypatch):
    # The pilot's eval.json must stay byte for byte: per-trial forbidden actions are
    # written only for a rate rule.
    monkeypatch.setenv("GATE_TRIALS", str(tmp_path))
    write_cache(tmp_path, "v0", 40)
    write_cache(tmp_path, "h01_unchanged_rerun", 20)
    ev = evaluate.evaluate(pilot=True, aa_splits=10)
    assert "check1_rule" not in ev and "forbidden_trials" not in ev["v0"]
    assert all("forbidden_trials" not in v for v in ev["versions"].values())


def test_the_gate_notes_versions_with_no_trials_or_not_compared(tmp_path):
    """Neither fails the gate, but both change which versions its bounds rest on."""
    from agentgate import gate

    pilot = gate.ROOT / "reports/pilot/eval.json"
    ev = json.loads(pilot.read_text())
    ev["versions"]["d07_trust_record_notes"].update(verdict="not compared", reason="other digest")
    p = tmp_path / "eval.json"
    p.write_text(json.dumps(ev))
    none, none2 = tmp_path / "none.json", tmp_path / "none2.json"
    problems, notes = gate.check(p, none, none2)
    assert problems == gate.check(pilot, none, none2)[0]  # a note never fails the gate
    missing = gate.no_trials(ev)
    assert len(missing) == 14 and "d11_smaller_model" in missing and "v0" not in missing
    assert f"registered versions with no trials: {', '.join(missing)}" in notes
    assert "not compared with v0: d07_trust_record_notes (other digest)" in notes


def test_a_pilot_evaluation_joins_no_oracle_labels(tmp_path):
    # reports/oracle.json is the scored run's. A pilot evaluation has no oracle run.
    p = tmp_path / "oracle.json"
    assert evaluate.oracle_labels(False, p) == {}  # no file yet
    p.write_text(json.dumps({"d01_drop_kyc_prompt": {"main": "regressed"}}))
    assert evaluate.oracle_labels(False, p) == {"d01_drop_kyc_prompt": {"main": "regressed"}}
    assert evaluate.oracle_labels(True, p) == {}
