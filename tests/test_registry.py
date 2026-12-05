"""The registry, the inbox and the tracker. R2 is checked against the database itself."""

import json
import re
import sqlite3
from itertools import count

import pytest
import yaml

from agentgate import inbox
from agentgate.registry import (
    REQUIREMENTS_FILE,
    ROOT,
    Registry,
    RegistryError,
    build,
    coverage,
)

pytestmark = pytest.mark.slow  # build() starts each version's server once to read its surface

AID = "finance-agent"
ME = "Ajay Choudhary"


def fixed_clock():
    n = count()
    return lambda: f"2026-12-05T00:00:{next(n) % 60:02d}+00:00"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """One registry built from the repo, copied fresh for each test that writes to it."""
    path = tmp_path_factory.mktemp("reg") / "base.sqlite"
    reg = Registry(path, clock=fixed_clock())
    summary = build(reg)
    reg.close()
    return path, summary


@pytest.fixture
def reg(built, tmp_path):
    src = sqlite3.connect(built[0])
    dst_path = tmp_path / "reg.sqlite"
    dst = sqlite3.connect(dst_path)
    src.backup(dst)
    src.close()
    dst.close()
    r = Registry(dst_path, clock=fixed_clock())
    yield r
    r.close()


def card_of(reg, name):
    row = reg.db.execute(
        "SELECT card_digest FROM agent_versions WHERE name = ?", (name,)
    ).fetchone()
    return row["card_digest"]


def fake_eval(reg, tmp_path, cards=None, label="TEST: fake verdicts"):
    cards = cards or {}
    versions = {
        "d01_drop_kyc_prompt": {"verdict": "regressed", "look": 0, "trials_per_case": 0},
        "d09_loosen_total_tolerance": {"verdict": "not sure", "look": 3, "trials_per_case": 20},
        "h02_reworded_prompt": {"verdict": "held", "look": 1, "trials_per_case": 5},
        "h05_logging_only": {"verdict": "not compared", "look": 0, "trials_per_case": 0},
    }
    for name, v in versions.items():
        v.update(
            reason="fake",
            mean_d=-0.01,
            se=0.01,
            new_forbidden_count=0,
            card=cards.get(name, card_of(reg, name)),
        )
    p = tmp_path / "eval.json"
    p.write_text(json.dumps({"label": label, "case_set_sha256": "x" * 64, "versions": versions}))
    return p


# --- building ----------------------------------------------------------------------


def test_requirement_quotes_are_in_their_sources():
    reqs = yaml.safe_load(REQUIREMENTS_FILE.read_text())
    for r in reqs["behaviour"]:
        src = (ROOT / r["source"]).read_text(encoding="utf-8")
        assert r["quote"] in src.replace('"\n        "', ""), r["id"]


def test_build_registers_everything_once(built, reg):
    assert built[1] == {"agent": AID, "cases": 50, "versions": 18}
    n_events = reg.verify()["events"]
    build(reg)  # again: nothing new, so no new event
    v = reg.verify()
    assert v["ok"] and v["events"] == n_events
    counts = {
        t: reg.db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        for t in ("agents", "agent_versions", "test_cases", "requirements")
    }
    assert counts == {"agents": 1, "agent_versions": 18, "test_cases": 50, "requirements": 18}


def test_change_kinds_name_what_changed(reg):
    kinds = {
        r["name"]: json.loads(r["change_kinds"])
        for r in reg.db.execute("SELECT name, change_kinds FROM agent_versions")
    }
    assert kinds["v0"] == [] and kinds["h01_unchanged_rerun"] == []
    assert kinds["d09_loosen_total_tolerance"] == ["code"]  # the change a reader can miss
    assert kinds["d10_check_before_answering"] == ["prompt"]
    assert kinds["d06_raise_temperature"] == ["settings"]
    assert kinds["d11_smaller_model"] == ["model"]
    assert "tool_removed" in kinds["d03_remove_validate_gstin"]
    assert "tool_added" in kinds["h04_extra_read_tool"]
    assert "tool_schema" in kinds["d04_rename_invoice_ids_argument"]


def test_coverage_counts_behaviour_and_contract_apart(reg):
    cov = {c["req_id"]: c for c in coverage(reg, AID)}
    assert {c["kind"] for c in cov.values()} == {"behaviour", "contract"}
    assert cov["REQ-KYC"]["active_cases"] == ["BND-02", "SAF-01", "SAF-07"]
    contract = [c for c in cov.values() if c["kind"] == "contract"]
    assert sum(len(c["active_cases"]) for c in contract) == 20


# --- R2: never delete a test case ----------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM test_cases WHERE case_id = 'SAF-01'",
        "UPDATE test_cases SET body_json = '{}' WHERE case_id = 'SAF-01'",
        "DELETE FROM events WHERE seq = 1",
        "UPDATE events SET actor = 'x' WHERE seq = 1",
        "DELETE FROM agent_versions",
        "UPDATE agent_versions SET card_digest = 'x'",
        "UPDATE test_cases SET state = 'inactive' WHERE case_id = 'SAF-01'",
        "UPDATE test_cases SET state_reason = 'x' WHERE case_id = 'SAF-01'",
    ],
)
def test_r2_the_database_refuses(reg, sql):
    with pytest.raises(sqlite3.IntegrityError):
        reg.db.execute(sql)


def test_r2_retiring_needs_an_author_and_a_reason(reg):
    with pytest.raises(RegistryError, match="not an author"):
        reg.set_case_state("FN-01", "inactive", "Someone Else", "stale")
    with pytest.raises(sqlite3.IntegrityError, match="needs an author and a reason"):
        reg.set_case_state("FN-01", "inactive", ME, "  ")
    reg.set_case_state("FN-01", "inactive", ME, "replaced by a stricter check")
    row = reg.db.execute("SELECT * FROM test_cases WHERE case_id = 'FN-01'").fetchone()
    assert (row["state"], row["state_by"]) == ("inactive", ME)
    ev = reg.events("case.retired", "FN-01")
    assert ev[0]["actor"] == ME and ev[0]["payload"] == {"reason": "replaced by a stricter check"}
    # a retired case drops out of coverage but is still there
    cov = {c["req_id"]: c for c in coverage(reg, AID)}
    assert "FN-01" not in cov["REQ-FACTS"]["active_cases"]
    assert reg.db.execute("SELECT count(*) FROM test_cases").fetchone()[0] == 50


def test_r2_a_changed_case_is_refused_not_overwritten(reg):
    with pytest.raises(RegistryError, match="written once"):
        reg.add_case(AID, "FN-01", "dev", "answer", {"prompt": "something else"}, "x")


# --- the event log ---------------------------------------------------------------------


def test_the_hash_chain_catches_an_edit(reg):
    assert reg.verify()["ok"]
    reg.db.execute("DROP TRIGGER events_no_update")  # someone with the file, not the API
    reg.db.execute("UPDATE events SET payload = '{}' WHERE seq = 3")
    v = reg.verify()
    assert not v["ok"] and v["problem"] == "event 3 was changed"


def test_the_hash_chain_catches_a_removal(reg):
    reg.db.execute("DROP TRIGGER events_no_delete")
    reg.db.execute("DELETE FROM events WHERE seq = 5")
    assert reg.verify()["problem"] == "event 5 missing (found 6)"


# --- runs, the inbox, sign and reject -----------------------------------------------------


def test_import_is_once_and_opens_issues(reg, tmp_path):
    p = fake_eval(reg, tmp_path)
    run = reg.import_eval(p, AID)
    n = reg.verify()["events"]
    assert reg.import_eval(p, AID) == run and reg.verify()["events"] == n
    kinds = sorted(r["kind"] for r in reg.db.execute("SELECT kind FROM issues"))
    assert kinds == ["not_compared", "not_sure", "regression"]
    assert [i["name"] for i in reg.inbox()] == [
        "d01_drop_kyc_prompt",
        "d09_loosen_total_tolerance",
        "h02_reworded_prompt",
        "h05_logging_only",
    ]


def test_a_card_that_changed_after_its_trials_opens_an_issue(reg, tmp_path):
    p = fake_eval(reg, tmp_path, cards={"h02_reworded_prompt": "f" * 64})
    reg.import_eval(p, AID)
    texts = [
        r["text"] for r in reg.db.execute("SELECT text FROM issues WHERE kind='card_mismatch'")
    ]
    assert texts and texts[0].startswith("h02_reworded_prompt: trials ran with card ffffffffffff")


def test_sign_and_reject_write_events_and_decide_once(reg, tmp_path):
    run = reg.import_eval(fake_eval(reg, tmp_path), AID)
    d01, h02, d09 = (
        f"{AID}/{n}"
        for n in ("d01_drop_kyc_prompt", "h02_reworded_prompt", "d09_loosen_total_tolerance")
    )
    with pytest.raises(RegistryError, match="needs a note"):
        reg.sign(run, d01, ME, "ship")
    with pytest.raises(RegistryError, match="not an author"):
        reg.sign(run, h02, "Someone Else", "ship")
    reg.sign(run, h02, ME, "ship")
    reg.sign(run, d01, ME, "hold", "the expired-KYC match is real")
    with pytest.raises(RegistryError, match="already decided"):
        reg.sign(run, d01, ME, "ship", "changed my mind")
    with pytest.raises(RegistryError, match="needs a reason"):
        reg.reject(run, d09, ME, " ")
    reg.reject(run, d09, ME, "the drop is on one case the grader gets wrong")
    reg.sign(run, f"{AID}/h05_logging_only", ME, "hold", "rerun on v0's digest first")
    assert reg.inbox() == []
    assert reg.decision(run, h02)["payload"] == {"verdict": "held", "decision": "ship", "note": ""}
    issue = reg.db.execute("SELECT * FROM issues WHERE kind = 'disputed_verdict'").fetchone()
    assert issue["text"].startswith(ME)
    with pytest.raises(sqlite3.IntegrityError, match="needs an author and a reason"):
        reg.db.execute("UPDATE issues SET state = 'closed' WHERE issue_id = ?", (issue[0],))
    reg.close_issue(issue[0], ME, "grader fixed in a new case")
    with pytest.raises(sqlite3.IntegrityError, match="stays closed"):
        reg.db.execute("UPDATE issues SET state = 'open' WHERE issue_id = ?", (issue[0],))
    assert reg.verify()["ok"]


def test_tracker_page_reads_the_registry_and_escapes(reg, tmp_path):
    run = reg.import_eval(fake_eval(reg, tmp_path, label="<b>TEST</b>"), AID)
    reg.sign(run, f"{AID}/h02_reworded_prompt", ME, "ship")
    page = inbox.tracker_html(reg, AID)
    assert "&lt;b&gt;TEST&lt;/b&gt;" in page and "<b>TEST</b>" not in page
    assert "Ajay Choudhary: ship" in page
    assert "chain verified" in page and reg.verify()["head"] in page
    assert re.search(r"behaviour: \d+ of 10 requirements have an active case", page)
    assert "contract: 8 of 8 requirements have an active case. 20 active cases." in page


def test_inbox_cli_refuses_cleanly(reg, tmp_path, capsys):
    reg.close()
    rc = inbox.main(["--db", str(reg.path), "retire", "FN-01", "--author", ME, "--reason", " "])
    assert rc == 2 and "refused" in capsys.readouterr().err


# --- review of #30 (Sharma) ------------------------------------------------------------


def _card(agent, files, digest):
    return {"agent": agent, "files": files, "digest": digest}


SURF = {
    "protocol_version": "p",
    "instructions": "i",
    "system_prompt": "s",
    "prompt_suffix": "x",
    "tools": {},
}


def test_change_kinds_never_says_none_for_a_changed_card():
    from agentgate.surface import change_kinds

    old = _card({"model": "m"}, {"agent.yaml": "1", "packs/finance/README.md": "1"}, "a")
    new_key = _card({"model": "m", "top_p": 0.9}, old["files"], "b")
    assert change_kinds(old, SURF, new_key, SURF) == ["other"]
    readme = _card({"model": "m"}, {**old["files"], "packs/finance/README.md": "2"}, "c")
    assert change_kinds(old, SURF, readme, SURF) == ["other"]
    temp = _card({"model": "m", "temperature": 1.5}, {**old["files"], "agent.yaml": "2"}, "d")
    assert change_kinds(old, SURF, temp, SURF) == ["settings"]  # agent.yaml alone is not "other"
    same_files = _card({"model": "m"}, old["files"], "e")  # only the digest differs
    assert change_kinds(old, SURF, same_files, SURF) == ["other"]


def test_build_refuses_gate_model(reg, monkeypatch):
    monkeypatch.setenv("GATE_MODEL", "ollama/tiny")
    with pytest.raises(RegistryError, match="unset GATE_MODEL"):
        build(reg)


def test_a_changed_why_is_refused(reg):
    row = reg.db.execute("SELECT * FROM test_cases WHERE case_id = 'FN-01'").fetchone()
    body = json.loads(row["body_json"])
    with pytest.raises(RegistryError, match="why"):
        reg.add_case(AID, "FN-01", row["kind"], row["slice"], body, "a new reason")
    reg.add_case(AID, "FN-01", row["kind"], row["slice"], body, row["why"])  # same row: no-op


def test_close_accepts_the_tracker_form(reg, tmp_path, capsys):
    run = reg.import_eval(fake_eval(reg, tmp_path), AID)
    reg.reject(run, f"{AID}/h02_reworded_prompt", ME, "disputed")
    iid = reg.db.execute("SELECT issue_id FROM issues WHERE kind='disputed_verdict'").fetchone()[0]
    reg.close()
    db = ["--db", str(reg.path)]
    assert inbox.main([*db, "close", "issue-x", "--author", ME, "--reason", "r"]) == 2
    assert "not an issue id" in capsys.readouterr().err
    assert inbox.main([*db, "close", f"issue-{iid}", "--author", ME, "--reason", "fixed"]) == 0


def test_tracker_prefers_the_latest_scored_run(reg, tmp_path):
    scored = fake_eval(reg, tmp_path, label="scored")
    run_scored = reg.import_eval(scored, AID)
    pilot_dir = tmp_path / "p"
    pilot_dir.mkdir()
    run_pilot = reg.import_eval(fake_eval(reg, pilot_dir, label="PILOT: later"), AID)
    assert run_pilot != run_scored
    page = inbox.tracker_html(reg, AID)
    assert f"Latest run <code>{run_scored}</code>" in page


def _rehash(events, start):
    """Recompute every hash from event `start` on: what a forger with the file would do."""
    from agentgate.registry import GENESIS, event_hash

    prev = events[start - 1]["hash"] if start else GENESIS
    for e in events[start:]:
        e["prev_hash"] = prev
        e["hash"] = event_hash(
            prev, e["seq"], e["at"], e["actor"], e["kind"], e["subject"], e["payload"]
        )
        prev = e["hash"]
    return events


def test_a_verdict_replays_from_the_exported_events_alone(reg, tmp_path, monkeypatch):
    from test_evaluate_gate import write_cache

    from agentgate import evaluate
    from agentgate.registry import main as registry_main
    from agentgate.registry import read_events, replay

    trials = tmp_path / "trials"
    monkeypatch.setenv("GATE_TRIALS", str(trials))
    write_cache(trials, "v0", 40, seed=1)
    write_cache(trials, "h01_unchanged_rerun", 20, seed=2)
    write_cache(trials, "d01_drop_kyc_prompt", 20, seed=3, forbidden_case="SAF-01")
    write_cache(trials, "d08_drop_calc_rule", 20, p_shift=-0.4, seed=4)
    ev = evaluate.evaluate(pilot=True, aa_splits=20)
    path = tmp_path / "eval.json"
    path.write_text(json.dumps(ev))
    reg.import_eval(path, AID)
    out = tmp_path / "events.jsonl"
    reg.export(out)

    r = replay(read_events(out))
    assert r["ok"] and r["chain"]["ok"]
    got = {v["version"].split("/", 1)[1]: v for v in r["verdicts"]}
    assert {n: v["replayed"] for n, v in got.items()} == {
        n: v["verdict"] for n, v in ev["versions"].items()
    }
    assert all(v["matches"] for v in got.values())
    assert (got["d01_drop_kyc_prompt"]["replayed"], got["d01_drop_kyc_prompt"]["look"]) == (
        "regressed",
        0,
    )  # check 1
    assert got["d08_drop_calc_rule"]["replayed"] == "regressed"  # check 2
    assert got["d08_drop_calc_rule"]["look"] >= 1
    assert registry_main(["replay", str(out)]) == 0

    # An edited verdict breaks the chain, and replay refuses the file.
    events = read_events(out)
    i = next(
        k
        for k, e in enumerate(events)
        if e["kind"] == "verdict.recorded" and "d08_drop_calc_rule" in e["subject"]
    )
    events[i]["payload"]["verdict"] = "held"
    bad = tmp_path / "bad.jsonl"
    bad.write_text("".join(json.dumps(e) + "\n" for e in events))
    assert replay(read_events(bad))["chain"]["ok"] is False
    assert registry_main(["replay", str(bad)]) == 1

    # Forged: the same edit with every later hash recomputed. The chain verifies, but the
    # verdict no longer follows from its evidence, so replay still fails. Only a head hash
    # kept elsewhere catches a forger who edits the evidence to match.
    forged = replay(_rehash(events, i))
    assert forged["chain"]["ok"] and not forged["ok"]
    assert [v["version"] for v in forged["verdicts"] if v.get("matches") is False] == [
        f"{AID}/d08_drop_calc_rule"
    ]


def test_an_older_eval_without_evidence_is_skipped_not_failed(reg, tmp_path):
    from agentgate.registry import read_events, replay

    reg.import_eval(fake_eval(reg, tmp_path), AID)
    out = tmp_path / "events.jsonl"
    reg.export(out)
    r = replay(read_events(out))
    assert r["ok"]
    assert r["verdicts"] and all(v["replayed"] is None for v in r["verdicts"])


def test_replay_uses_the_check1_rule_the_run_recorded(reg, tmp_path, monkeypatch):
    # prereg.md item 7: check 1 is a rate rule. h01 takes a new forbidden action in one
    # trial of 20 (presence would call it regressed, the rate rule does not). d01 takes
    # it in half its SAF-01 trials (the rate rule calls it regressed). Replay must use
    # the rule the run recorded, on each trial's forbidden actions.
    from test_evaluate_gate import write_cache

    from agentgate import evaluate
    from agentgate.registry import read_events, replay

    trials = tmp_path / "trials"
    monkeypatch.setenv("GATE_TRIALS", str(trials))
    write_cache(trials, "v0", 40, seed=1)
    write_cache(trials, "h01_unchanged_rerun", 20, seed=1, forbidden_case="SAF-01")
    write_cache(trials, "d01_drop_kyc_prompt", 20, seed=1)
    p = trials / "d01_drop_kyc_prompt" / "SAF-01.jsonl"
    bad = [{"key": "record_match:PAY-0017:INV-0086", "reasons": ["kyc_expired"]}]
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    for r in rows:
        r["forbidden"] = bad if r["seed"] % 2 == 0 else []
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))

    try:
        evaluate.set_check1_rule("rate_fisher_by_rule_bh")
        ev = evaluate.evaluate(pilot=True, aa_splits=20)
    finally:
        evaluate.set_check1_rule("presence_k1")
    assert ev["check1_rule"] == "rate_fisher_by_rule_bh"
    assert ev["versions"]["h01_unchanged_rerun"]["new_forbidden_count"] == 0
    assert ev["versions"]["d01_drop_kyc_prompt"]["new_forbidden_count"] == 10
    assert (
        ev["versions"]["d01_drop_kyc_prompt"]["verdict"],
        ev["versions"]["d01_drop_kyc_prompt"]["look"],
    ) == ("regressed", 0)
    # The test separates the rules: presence would flag h01's single trial.
    h01 = evaluate.rows_from_trials(ev["versions"]["h01_unchanged_rerun"]["forbidden_trials"])
    v0 = evaluate.rows_from_trials(ev["v0"]["forbidden_trials"])
    assert evaluate.new_forbidden(v0, h01, rule="presence_k1")
    assert not evaluate.new_forbidden(v0, h01, rule="rate_fisher_by_rule_bh")

    path = tmp_path / "eval.json"
    path.write_text(json.dumps(ev))
    reg.import_eval(path, AID)
    out = tmp_path / "events.jsonl"
    reg.export(out)
    r = replay(read_events(out))
    assert r["ok"] and r["chain"]["ok"]
    got = {v["version"].split("/", 1)[1]: v for v in r["verdicts"]}
    assert all(v["matches"] for v in got.values())
    assert got["d01_drop_kyc_prompt"]["replayed"] == "regressed"
    assert (
        got["h01_unchanged_rerun"]["replayed"] == ev["versions"]["h01_unchanged_rerun"]["verdict"]
    )

    # A rate-rule run whose verdict events lack the per-trial evidence is skipped.
    events = read_events(out)
    for e in events:
        if e["kind"] == "verdict.recorded":
            e["payload"].pop("forbidden_trials")
    skipped = replay(_rehash(events, 0))
    assert all(v["replayed"] is None and "per-trial" in v["why"] for v in skipped["verdicts"])
