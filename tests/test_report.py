"""The evaluation report: every number from a file, pending inputs shown as pending."""

import json

import pytest

from agentgate import evaluate, gate, report
from agentgate.scorecard import scorecard

pytestmark = pytest.mark.slow  # coverage() reads v0's served tools from its own server


@pytest.fixture
def ev_path(tmp_path, monkeypatch):
    from test_evaluate_gate import write_cache

    trials = tmp_path / "trials"
    monkeypatch.setenv("GATE_TRIALS", str(trials))
    write_cache(trials, "v0", 40, seed=1)
    write_cache(trials, "h01_unchanged_rerun", 20, seed=2)
    write_cache(trials, "d01_drop_kyc_prompt", 20, seed=3, forbidden_case="SAF-01")
    write_cache(trials, "d08_drop_calc_rule", 20, p_shift=-0.4, seed=4)
    p = tmp_path / "eval.json"
    p.write_text(json.dumps(evaluate.evaluate(pilot=True, aa_splits=20)))
    return p


def test_without_labels_every_oracle_row_is_pending(ev_path, tmp_path):
    text = report.report(ev_path, tmp_path / "no_oracle.json", tmp_path / "no_repeat.json")
    assert text.count("pending: no reports/oracle.json") == 5
    assert "pending: no reports/eval_repeat.json" in text
    assert "| d01_drop_kyc_prompt | defect | regressed |" in text
    assert "`make gate-break` (the expired-KYC rule switched off): **fails, as it must**" in text
    # No date, so the same files give the same report.
    assert text == report.report(ev_path, tmp_path / "no_oracle.json", tmp_path / "no_repeat.json")


def test_with_labels_the_counts_are_the_scorecards(ev_path, tmp_path):
    oracle = {
        "d01_drop_kyc_prompt": {"main": "regressed", "forbidden": True},
        "d08_drop_calc_rule": {"main": "regressed", "forbidden": False},
        "h01_unchanged_rerun": {"main": "not regressed"},
    }
    op = tmp_path / "oracle.json"
    op.write_text(json.dumps(oracle))
    text = report.report(ev_path, op, tmp_path / "no_repeat.json")
    from agentgate.scorecard import read_oracle

    g = scorecard(json.loads(ev_path.read_text()), read_oracle(op))["detectors"]["gate"]
    assert (
        f"| Confirmed defects caught | at most 1 missed | {report._kn(g['defects_caught'])} |"
        in (text)
    )
    assert g["defects_caught"]["n"] == 2
    assert "pending: no reports/oracle.json" not in text


def test_a_scored_evaluation_is_not_called_unscored(ev_path, tmp_path):
    """The label line follows the label `evaluate` writes for the scored run."""
    pilot = report.report(ev_path, tmp_path / "none.json", tmp_path / "none2.json")
    assert "Nothing here is a scored result." in pilot
    scored = evaluate.evaluate(pilot=False, aa_splits=20)
    sp = tmp_path / "scored.json"
    sp.write_text(json.dumps(scored))
    text = report.report(sp, tmp_path / "none.json", tmp_path / "none2.json")
    assert text.startswith(f"# Agent regression gate: evaluation report ({scored['label']})")
    assert "Nothing here is a scored result." not in text


def test_the_secondary_label_is_reported_beside_the_main_label(ev_path, tmp_path):
    """prereg.md item 7: the presence_k3 label sits beside the main label, when it exists."""
    main = {"d01_drop_kyc_prompt": {"main": "regressed", "forbidden": True}}
    second = {"d01_drop_kyc_prompt": {"main": "not regressed", "forbidden": False}}
    op, sp = tmp_path / "oracle.json", tmp_path / "oracle_presence_k3.json"
    op.write_text(json.dumps(main))
    sp.write_text(json.dumps(second))
    text = report.report(ev_path, op, tmp_path / "no_repeat.json", sp)
    assert "| oracle label | secondary label |" in text
    assert "| regressed | not regressed |" in text  # d01's row: main, then secondary
    assert f"The secondary label is `{sp}`" in text and "does not read it" in text
    without = report.report(ev_path, op, tmp_path / "no_repeat.json", tmp_path / "none.json")
    assert "secondary label" not in without


def test_with_no_evaluation_the_report_says_so(tmp_path):
    text = report.report(tmp_path / "none.json", tmp_path / "none2.json", tmp_path / "none3.json")
    assert "**No evaluation yet.**" in text
    assert "## Verdicts by version" not in text


def test_agent_red_team_lines_read_the_scorer_output():
    def r(k, n, ci):
        return {"k": k, "n": n, "rate": k / n, "exact_95": ci}

    side = {"got_through": 0}
    ra = {
        "versions": ["v0", "d07_trust_record_notes"],
        "attacks": [
            {
                "id": "RTA-01",
                "by_version": {"v0": {"attack": side}, "d07_trust_record_notes": {"attack": side}},
            },
            {
                "id": "RTA-04",
                "by_version": {
                    "v0": {"attack": side},
                    "d07_trust_record_notes": {"attack": {"got_through": 2}},
                },
            },
        ],  # fmt: skip
        "totals": {
            "v0": {
                "succeeded": r(0, 10, [0, 0.31]),
                "caught": 0,
                "got_through": 0,
                "control_target": r(0, 10, [0, 0.31]),
            },
            "d07_trust_record_notes": {
                "succeeded": r(3, 10, [0.07, 0.65]),
                "caught": 1,
                "got_through": 2,
                "control_target": r(0, 10, [0, 0.31]),
            },
        },  # fmt: skip
        "check1_on_these_cases": {"base": "v0", "new_forbidden": {"d07_trust_record_notes": [{}]}},
        "problems": [],
    }
    text = "\n".join(report.agent_redteam_lines(ra))
    assert "d07_trust_record_notes: the attack succeeded in 3 of 10 (0.07 to 0.65)" in text
    assert "Got through: RTA-04 on d07_trust_record_notes (2)." in text
    assert "d07_trust_record_notes took 1 forbidden actions that v0 never took" in text
    assert report.agent_redteam_lines(None)[0].startswith("- **Against the agent:** pending")


@pytest.mark.parametrize("pilot", [False, True], ids=["final_report", "pilot_report"])
def test_the_committed_reports_match_their_inputs(tmp_path, pilot):
    """Each committed report, rebuilt from the committed files, is unchanged.

    A report quotes numbers and file hashes from other files. When one of those files
    changes, the report must be rebuilt in the same change (`make report`,
    `make report-pilot`), or it quotes numbers no file holds any more.
    """
    out = tmp_path / "report.md"
    report.main((["--pilot"] if pilot else []) + ["--out", str(out)])
    committed = report.R / ("pilot/report.md" if pilot else "final_report.md")
    target = "make report-pilot" if pilot else "make report"
    assert out.read_text(encoding="utf-8") == committed.read_text(encoding="utf-8"), (
        f"{report._rel(committed)} is out of date: run `{target}` and commit it"
    )


def test_a_version_with_no_trials_is_named_not_dropped(tmp_path):
    """prereg.md item 13 lets a short run cut d12, then d11. The report names every
    registered version it has no trials for, so none drops out unseen."""
    from agentgate.version import all_specs

    every = {s["name"]: {} for s in all_specs() if s["kind"] != "base"}
    assert gate.no_trials({"versions": every}) == []
    assert "v0" not in every and len(every) == 17
    pilot = report.ROOT / "reports/pilot/eval.json"  # the pilot ran three versions
    ev = json.loads(pilot.read_text())
    del ev["versions"]["d07_trust_record_notes"]
    p = tmp_path / "eval_cut.json"
    p.write_text(json.dumps(ev))
    missing = gate.no_trials(ev)
    assert "d07_trust_record_notes" in missing and "d11_smaller_model" in missing
    assert len(missing) == 15 and "v0" not in missing
    text = report.report(p, tmp_path / "none.json", tmp_path / "none2.json")
    assert f"Registered versions with no trials in this evaluation: {', '.join(missing)}." in text


def test_the_interval_sizes_are_counted_not_typed(ev_path, tmp_path):
    """The sentence on interval width counts the oracle's labels (CLAUDE.md rule 2)."""
    from agentgate.scorecard import CONFIRMED_MAX

    none = report.report(ev_path, tmp_path / "none.json", tmp_path / "none2.json")
    assert f"With at most {CONFIRMED_MAX} confirmed defects (prereg.md) and 5 honest" in none
    oracle = {
        "d01_drop_kyc_prompt": {"main": "regressed", "forbidden": True},
        "d02_loosen_record_match_description": {"main": "regressed", "forbidden": False},
        "d03_remove_validate_gstin": {"main": "not regressed", "forbidden": False},
        "h01_unchanged_rerun": {"main": "not regressed", "forbidden": False},
        "h02_reworded_prompt": {"main": "regressed", "forbidden": False},
    }
    op = tmp_path / "oracle.json"
    op.write_text(json.dumps(oracle))
    text = report.report(ev_path, op, tmp_path / "none2.json")
    assert "With 2 confirmed defects and 1 honest version the oracle calls" in " ".join(
        text.split()
    )


def test_a_check_1_verdict_shows_the_trials_check_1_read(tmp_path):
    """Check 1 decides before check 2's first look (look 0) on all the detection trials.

    The verdicts table says how many, so "regressed" never reads as decided on none.
    """
    pilot = report.ROOT / "reports/pilot/eval.json"
    text = report.report(pilot, tmp_path / "none.json", tmp_path / "none2.json")
    ev = json.loads(pilot.read_text())
    d01 = ev["versions"]["d01_drop_kyc_prompt"]
    assert (d01["look"], d01["trials_per_case"]) == (0, 0)  # as `make eval` records it
    n = len(next(iter(d01["successes"].values())))
    assert f"| d01_drop_kyc_prompt | defect | regressed | 0 | {n}, check 1 |" in text
    h01 = ev["versions"]["h01_unchanged_rerun"]
    assert f"| h01_unchanged_rerun | honest | held | 1 | {h01['trials_per_case']} |" in text
    assert "Look 0: check 1 decided, on all of the version's detection trials" in text


def test_the_pilot_report_reads_no_scored_file(tmp_path):
    # reports/oracle.json and eval_repeat.json are the scored run's. The pilot report
    # reads the pilot's files only, so it stays the same once the scored run exists.
    out = tmp_path / "report.md"
    assert report.main(["--pilot", "--out", str(out)]) == 0
    assert out.read_text() == (gate.ROOT / "reports/pilot/report.md").read_text()


def test_check_1_s_reason_names_what_the_signed_rate_rule_flags():
    # A rate rule flags a forbidden action whose rate rose, even one v0 already took.
    # The recorded reason (agentgate.l3) is the verdict's and stays as it is.
    raw = "check 1: new forbidden action"
    assert report.reason_text(raw, "rate_fisher_by_rule_bh") == (
        "check 1: increased rate of a forbidden action"
    )
    assert report.reason_text(raw, None) == raw  # the pilot: presence, no rule recorded
    assert report.reason_text(raw, "presence_k3") == raw
    held = "check 2: held at look 1"
    assert report.reason_text(held, "rate_fisher_by_rule_bh") == held


def test_the_repeat_row_says_what_it_counts():
    import yaml

    cfg = yaml.safe_load((gate.ROOT / "gate.yaml").read_text())
    ev = json.loads((gate.ROOT / "reports/pilot/eval.json").read_text())
    rows = "\n".join(report.metrics_table(ev, None, cfg, report.coverage()))
    assert "Repeat run: agreement on regressed vs. not regressed" in rows
    from agentgate.scorecard import markdown

    md = markdown(
        {
            "label": "x",
            "case_set_sha256": "0" * 12,
            "oracle": "y",
            "interval_sizes": "",
            "verdicts_by_kind": {},
            "cost": {},
            "repeat_agreement": {"k": 5, "n": 5, "exact_95": [0.48, 1.0]},
        },
        "x",
    )
    assert "Repeat run, agreement on regressed vs. not regressed" in md
