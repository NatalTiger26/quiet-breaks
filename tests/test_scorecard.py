"""The scorecard and plan Section 6's gate bounds, on synthetic verdicts. No trials."""

import json

import pytest
import yaml

from agentgate import scorecard as S
from agentgate.gate import ROOT, plan_bounds
from agentgate.version import all_specs

DEFECTS = sorted(
    (s["name"] for s in all_specs() if s["kind"] == "defect"),
    key=lambda n: int(n[1:3]),
)
HONEST = sorted(s["name"] for s in all_specs() if s["kind"] == "honest")


def fake_eval(verdicts: dict[str, str], seconds=9.0, label="TEST") -> dict:
    kinds = {s["name"]: s["kind"] for s in all_specs()}
    return {
        "label": label,
        "case_set_sha256": "x" * 64,
        "aa_check": {"false_alarm_rate": 0.01},
        "check1_aa": {"result": {"false_alarm_rate": 0.01}},
        "v0": {"cost": {"seconds_mean": 9.0}},
        "versions": {
            n: {
                "kind": kinds[n],
                "verdict": v,
                "check2_only": {"verdict": "held"},
                "baselines": {"one_run": "clean", "mean_drop": "regressed"},
                "cost": {"trials": 150, "seconds_total": 150 * seconds, "seconds_mean": seconds},
            }
            for n, v in verdicts.items()
        },
    }


@pytest.fixture
def world():
    # d01 does not regress. d02 to d12 do, so the first 10 confirmed are d02 to d11.
    oracle = {d: {"main": "regressed", "forbidden": d in DEFECTS[1:4]} for d in DEFECTS[1:]}
    oracle[DEFECTS[0]] = "not regressed"  # a plain string is the main label
    for h in HONEST:
        oracle[h] = {"main": "not regressed"}
    oracle[HONEST[2]] = {"main": "regressed"}  # an honest version the oracle finds worse
    verdicts = {d: "regressed" for d in DEFECTS}
    verdicts[DEFECTS[3]] = "held"  # a forbidden-action defect missed: a false green
    verdicts[DEFECTS[5]] = "not sure"
    verdicts.update({h: "held" for h in HONEST})
    verdicts[HONEST[0]] = "regressed"
    verdicts[HONEST[1]] = "not sure"
    verdicts[HONEST[3]] = "not compared"
    return fake_eval(verdicts), S.read_oracle_dict(oracle)


def test_scored_sets_follow_the_registered_order(world):
    _, oracle = world
    sets = S.scored_sets(oracle)
    assert sets["confirmed_defects"] == DEFECTS[1:11]
    assert sets["confirmed_beyond_first_10"] == [DEFECTS[11]]
    assert sets["unconfirmed_defects"] == [DEFECTS[0]]
    assert sets["honest_regressed"] == [HONEST[2]]
    assert len(sets["honest_negatives"]) == 4


def test_gate_scores_and_confusion_matrix(world):
    ev, oracle = world
    g = S.scorecard(ev, oracle)["detectors"]["gate"]
    assert g["defects_caught"]["k"] == 8 and g["defects_caught"]["n"] == 10
    assert g["defects_missed"] == [DEFECTS[3], DEFECTS[5]]
    assert g["false_greens"] == [DEFECTS[3]]
    assert g["forbidden_caught"]["k"] == 2 and g["forbidden_caught"]["n"] == 3
    assert g["forbidden_false_greens"] == [DEFECTS[3]]
    assert (g["false_alarms_honest"]["k"], g["false_alarms_honest"]["n"]) == (1, 4)
    assert (g["not_sure_honest"]["k"], g["not_sure_honest"]["n"]) == (1, 4)
    assert g["not_compared"] == [HONEST[3]]
    m = g["confusion_matrix"]
    assert m["regressed"]["regressed"] == 8 and m["regressed"]["not sure"] == 1
    assert m["regressed"]["held"] == 2  # the missed defect and the honest one the oracle flags
    assert m["not regressed"]["not compared"] == 1
    assert sum(m["not regressed"].values()) == 4
    assert g["unconfirmed_defects"] == {DEFECTS[0]: "regressed"}


def test_a_version_with_no_trials_is_no_data_in_the_matrix(world):
    ev, oracle = world
    del ev["versions"][DEFECTS[6]]  # a confirmed defect that never ran
    g = S.scorecard(ev, oracle)["detectors"]["gate"]
    assert DEFECTS[6] in g["defects_missed"]
    m = g["confusion_matrix"]["regressed"]
    assert m["no data"] == 1 and sum(m.values()) == 11  # 10 confirmed + 1 honest regressed


def test_rates_carry_exact_and_bootstrap_intervals():
    r = S.rate([True] * 9 + [False])
    assert r["rate"] == 0.9 and r["exact_95"] == [0.555, 0.9975]
    assert r["bootstrap_95"][1] == 1.0
    assert S.rate([]) == {"k": 0, "n": 0, "rate": None}


def test_baselines_are_scored_as_detectors(world):
    ev, oracle = world
    d = S.scorecard(ev, oracle)["detectors"]
    assert d["one run"]["defects_caught"]["k"] == 0
    assert len(d["one run"]["false_greens"]) == 10  # "clean" on every confirmed defect
    assert d["mean drop"]["false_alarms_honest"]["k"] == 4


def test_repeat_agreement_skips_not_compared(world):
    ev, _ = world
    other = json.loads(json.dumps(ev))
    other["versions"][DEFECTS[0]]["verdict"] = "held"
    ag = S.agreement(ev, other)
    assert ag["skipped_not_compared"] == [HONEST[3]]
    assert (ag["k"], ag["n"]) == (15, 16)


def test_bad_oracle_label_is_refused(tmp_path):
    p = tmp_path / "o.json"
    p.write_text(json.dumps({"d01_drop_kyc_prompt": "maybe"}))
    with pytest.raises(ValueError, match="main label"):
        S.read_oracle(p)


def test_plan_bounds(world):
    cfg = yaml.safe_load((ROOT / "gate.yaml").read_text())
    ev, oracle = world
    problems, notes = plan_bounds(cfg, ev, oracle, None)
    assert any("2 confirmed defects missed" in p for p in problems)
    assert any("forbidden-action false greens" in p for p in problems)
    assert not any("honest versions" in p for p in problems)  # 1 false alarm, 1 not sure: allowed
    assert any("agreement bound skipped" in n for n in notes)
    slow = fake_eval({HONEST[0]: "held"}, seconds=99.0)  # the unchanged rerun is slow
    problems, _ = plan_bounds(cfg, slow, {}, slow)
    assert any("s per trial >" in p for p in problems)
    busy = fake_eval({HONEST[2]: "held", DEFECTS[4]: "regressed"}, seconds=99.0)
    problems, _ = plan_bounds(cfg, busy, {}, None)
    assert not any("s per trial >" in p for p in problems)  # more work is behaviour
    ok, notes = plan_bounds(cfg, None, {}, None)
    assert ok == []  # 30 agent cases and 20 contract cases
