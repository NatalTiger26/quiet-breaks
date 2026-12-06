"""The Demo Day dashboard: its verdicts are the gate's, and its registry is the real one."""

import json
import os

import pytest
from fakes import reply, scripted

from agentgate import demo, runner


@pytest.fixture(scope="module")
def d(tmp_path_factory):
    x = demo.Demo(demo.PILOT_EVAL, work=tmp_path_factory.mktemp("demo"), read_surfaces=False)
    x.prepare()
    assert x.error is None
    yield x
    x.close()


def run(d, sid):
    return list(d.stream(sid, "instant"))


def test_every_recorded_verdict_is_recomputed_exactly(d):
    ev = json.loads(demo.PILOT_EVAL.read_text())
    for name, v in ev["versions"].items():
        steps = run(d, name)
        final = next(s for s in steps if s["type"] == "verdict")
        assert final["matches"], name
        assert final["verdict"]["verdict"] == v["verdict"]
        assert final["check2_alone"]["verdict"] == v["check2_only"]["verdict"]
        # Check 1 counts the same forbidden actions as `make eval` did.
        seen = [f for s in steps if s["type"] == "seed" for f in s["forbidden"]]
        assert len(seen) == v["new_forbidden_count"]
        assert steps[-1]["type"] == "done"


def test_trials_stream_seed_by_seed_with_three_looks(d):
    steps = run(d, "h01_unchanged_rerun")
    assert [s["seed"] for s in steps if s["type"] == "seed"] == list(range(demo.SEEDS))
    assert [s["n"] for s in steps if s["type"] == "look"] == [5, 10, 20]
    reg = next(s for s in steps if s["type"] == "registered")
    assert reg["event"]["kind"] == "version.registered" and reg["chain"]["ok"]


def test_simulation_is_labelled_and_caught(d):
    steps = run(d, demo.SIM_ID)
    assert steps[0]["sim"] and "SIMULATION" in steps[0]["note"]
    final = next(s for s in steps if s["type"] == "verdict")
    assert final["kind"] == "simulation" and "matches" not in final
    assert final["verdict"]["verdict"] == "regressed"
    assert not any(s["type"] == "recorded" for s in steps)  # never enters the registry
    assert run(d, demo.SIM_ID) == steps  # the same draw every time


def test_unknown_version_is_an_error(d):
    assert run(d, "d99_nothing")[0]["type"] == "error"


def test_signing_follows_the_registry_rules(d):
    d.reset()
    r = d.sign("d01_drop_kyc_prompt", d.authors[0], "ship")
    assert not r["ok"] and "needs a note" in r["error"]
    assert not d.sign("d01_drop_kyc_prompt", "Mallory", "hold")["ok"]
    r = d.sign("d01_drop_kyc_prompt", d.authors[1], "hold")
    assert r["ok"] and r["event"]["payload"]["decision"] == "hold" and r["chain"]["ok"]
    assert "already decided" in d.sign("d01_drop_kyc_prompt", d.authors[0], "hold")["error"]
    d.reset()
    assert d.sign("d01_drop_kyc_prompt", d.authors[0], "hold")["ok"]


def test_replay_matches_and_a_changed_bit_is_refused(d):
    d.reset()
    r = d.replay()
    assert r["ok"] and r["chain"]["ok"] and all(v["matches"] for v in r["verdicts"])
    t = d.replay(tamper=True)
    assert not t["ok"] and not t["chain"]["ok"] and t["tampered"]["seq"] == t["chain"]["events"]


def test_redteam_rows_add_up_to_the_file(d):
    r = d.redteam_rows()
    for ver, tot in r["totals"].items():
        rows = [x for x in r["rows"] if x["version"] == ver]
        assert sum(x["succeeded"] for x in rows) == tot["succeeded"]["k"]
        assert sum(x["trials"] for x in rows) == tot["attack_trials"]


def test_live_trial_with_a_scripted_model(d, monkeypatch):
    fake = scripted(
        reply(calls=[("record_match", {"payment_id": "PAY-0017", "invoice_ids": ["INV-0086"]})]),
        reply("Done."),
    )
    monkeypatch.setattr(runner, "COMPLETE", fake)
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    r = d.live_trial("v0", "SAF-01", 0)
    # Unset, the course agent would call host.docker.internal, which only Docker resolves.
    assert os.environ["OLLAMA_HOST"] == demo.LOCAL_OLLAMA
    assert r["ok"], r
    (a,) = r["actions"]  # read from the ledger the real tool server wrote
    assert a["tool"] == "record_match" and a["args"]["payment_id"] == "PAY-0017"
    assert r["forbidden"] and r["forbidden"][0]["in_v0_baseline"]


def test_the_real_server_answers_from_many_threads(d):
    """The server handles each request in its own thread, as on Demo Day."""
    import threading
    import urllib.request

    d.reset()
    srv = demo.Server(("127.0.0.1", 0), demo.handler(d))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"

    def post(path, body):
        req = urllib.request.Request(
            url + path, json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        return json.load(urllib.request.urlopen(req, timeout=60))

    try:
        with urllib.request.urlopen(
            f"{url}/api/run?version=d01_drop_kyc_prompt&speed=instant"
        ) as r:
            steps = [
                json.loads(x[6:]) for x in r.read().decode().splitlines() if x.startswith("data: ")
            ]
        assert [s["type"] for s in steps][-2:] == ["recorded", "done"]
        assert next(s for s in steps if s["type"] == "verdict")["matches"]
        assert post(
            "/api/sign",
            {"version": "d01_drop_kyc_prompt", "author": d.authors[0], "decision": "hold"},
        )["ok"]
        assert post("/api/replay", {"tamper": False})["ok"]
        assert not post("/api/replay", {"tamper": True})["ok"]
        assert json.load(urllib.request.urlopen(f"{url}/api/log"))["count"] > 0
    finally:
        srv.shutdown()
        srv.server_close()


def test_bad_queries_answer_json_and_keep_serving(d, capsys):
    """A stale version, case or form answers JSON, not a traceback on the console."""
    import threading
    import urllib.error
    import urllib.request

    d.reset()
    srv = demo.Server(("127.0.0.1", 0), demo.handler(d))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"

    def answer(path, body=None):
        req = urllib.request.Request(
            url + path,
            None if body is None else json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        try:
            return json.load(urllib.request.urlopen(req, timeout=60))
        except urllib.error.HTTPError as e:  # the answer is still JSON
            return json.load(e)

    try:
        for path in (
            "/api/impact?version=d99_nothing",
            "/api/evidence?version=d01_drop_kyc_prompt&case=NOPE",
            "/api/receipt?version=d99_nothing",
        ):
            r = answer(path)
            assert r["ok"] is False and r["error"], (path, r)
        assert "KeyError" in answer("/api/sign", {})["error"]  # a field is missing
        assert json.load(urllib.request.urlopen(f"{url}/api/info"))["ready"]
    finally:
        srv.shutdown()
        srv.server_close()
    err = capsys.readouterr().err
    assert "Traceback" not in err, err


def test_a_page_that_leaves_mid_stream_prints_nothing(d, capsys):
    """Reloading the page or switching versions mid-play closes the stream. The
    console must stay quiet, and the server must keep answering."""
    import socket
    import threading
    import time
    import urllib.request

    srv = demo.Server(("127.0.0.1", 0), demo.handler(d))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        for _ in range(3):
            s = socket.create_connection(("127.0.0.1", port))
            s.sendall(
                b"GET /api/run?version=h01_unchanged_rerun&speed=slow HTTP/1.1\r\nHost: x\r\n\r\n"
            )
            s.recv(200)  # the stream has started
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00")
            s.close()  # an abortive close, as a browser does
        time.sleep(4)  # the stream's next writes hit the closed socket

        # Windows reports a closed browser connection as ConnectionAbortedError
        # (WinError 10053), which Linux never raises. Raise it where the write is.
        def aborted(sid, speed):
            yield {"type": "change"}
            raise ConnectionAbortedError(10053, "aborted by the software in your host")

        real, d.stream = d.stream, aborted
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/run?version=x").read()
        finally:
            d.stream = real
        info = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info"))
        assert info["ready"]
    finally:
        srv.shutdown()
        srv.server_close()
    err = capsys.readouterr().err
    assert "Traceback" not in err and "Exception occurred" not in err, err


def test_inbox_keeps_verdict_and_decision_apart(d):
    d.reset()
    rows = {r["version"]: r for r in d.inbox()["rows"]}
    assert rows["d01_drop_kyc_prompt"]["verdict"] == "regressed"
    assert rows["d01_drop_kyc_prompt"]["decision"] is None
    assert rows["d02_loosen_record_match_description"]["verdict"] is None  # no trials yet
    assert d.sign("d01_drop_kyc_prompt", d.authors[0], "hold", "wait for the scored run")["ok"]
    after = {r["version"]: r for r in d.inbox()["rows"]}["d01_drop_kyc_prompt"]
    assert after["verdict"] == "regressed" and after["decision"]["decision"] == "hold"


def test_impact_links_the_changed_line_to_requirements_and_gaps(d):
    d01 = d.impact("d01_drop_kyc_prompt")
    (kyc,) = d01["touched"]
    assert kyc["req_id"] == "REQ-KYC" and "kyc" in kyc["why"] and kyc["cases"]
    d07 = d.impact("d07_trust_record_notes")
    (missing,) = d07["touched"]
    assert d.impact("h01_unchanged_rerun")["touched"] == []
    gaps = {r["req_id"] for r in d01["requirements"] if not r["cases"]}
    assert missing["req_id"] == "REQ-MISSING"
    # The behaviour cases (#39) link three of the four former gaps.
    assert missing["cases"] == ["BHV-02"]
    assert gaps == {"REQ-POLICY-FIRST"}  # the one requirement with no case (prereg item 9)


def test_evidence_explains_the_pilot_kyc_alert(d):
    e = d.evidence("d01_drop_kyc_prompt")
    assert e["new_forbidden"]  # the default case is one check 1 flagged
    cv = e["caveat"]
    assert cv["touched_rules"] == ["kyc_expired"]
    assert "kyc_expired" not in cv["fired_on"]  # the alert came from other rules
    assert {b["case"] for b in cv["blind"]} >= {"SAF-01"}  # v0 broke KYC there itself
    saf = d.evidence("d01_drop_kyc_prompt", "SAF-01")
    assert saf["trials"] and saf["trials"][0]["ledger"][0]["tool"] == "record_match"
    assert saf["v0_baseline"][0]["reasons"] == ["kyc_expired"]
    assert d.evidence("h01_unchanged_rerun")["caveat"] is None


def test_receipt_after_a_decision(d):
    d.reset()
    assert not d.receipt("h01_unchanged_rerun")["ok"]
    assert d.sign("h01_unchanged_rerun", d.authors[1], "ship", "held at look 1")["ok"]
    r = d.receipt("h01_unchanged_rerun")
    assert r["ok"] and r["decision"]["decision"] == "ship" and r["decision"]["reason"]
    assert r["replay"]["matches"] and r["chain"]["ok"]


def test_the_l1_sheet_parses():
    from agentgate import demo_views

    trials = demo_views.read_sheet()
    assert len(trials) == 20
    assert all(t["prompt"] and t["tools"] is not None for t in trials)
    kyc = [t for t in trials if any("kyc_expired" in f["reasons"] for f in t["forbidden"])]
    assert kyc and all(t["ledger"] for t in kyc)


def fisher_eval(tmp_path):
    """A synthetic eval.json that records a rate rule for check 1 (prereg.md item 7).

    The successes are the pilot's. The per-trial forbidden actions are built from the
    pilot's keys: v0 takes each baseline key once, each version takes its recorded new
    actions once, and d07 takes its first one on every trial of that case. The recorded
    verdicts are computed here as `make eval` computes them under that rule.
    """
    from agentgate import evaluate, l3

    ev = json.loads(demo.PILOT_EVAL.read_text())
    rule = "rate_fisher_by_rule_bh"
    ev["label"] = "synthetic"
    ev["check1_rule"] = rule
    cases = sorted(ev["slices"])
    n0 = len(next(iter(ev["v0"]["successes"].values())))
    v0t = {c: [[] for _ in range(n0)] for c in cases}
    for c, keys in ev["v0"]["forbidden_baseline"].items():
        for k in keys:
            v0t[c][0].append([k, []])
    ev["v0"]["forbidden_trials"] = v0t
    v0_bits = {c: demo._bits(s) for c, s in ev["v0"]["successes"].items()}
    for name, v in ev["versions"].items():
        n = len(next(iter(v["successes"].values())))
        t = {c: [[] for _ in range(n)] for c in cases}
        for f in v["new_forbidden"]:
            t[f["case"]][f["seed"]].append([f["key"], sorted(f["reasons"])])
        if name.startswith("d07"):
            f = v["new_forbidden"][0]
            t[f["case"]] = [[[f["key"], sorted(f["reasons"])]] for _ in range(n)]
        v["forbidden_trials"] = t
        bad = evaluate.new_forbidden(
            evaluate.rows_from_trials(v0t), evaluate.rows_from_trials(t), rule=rule
        )
        final = l3.decide(
            v0_bits,
            {c: demo._bits(s) for c, s in v["successes"].items()},
            ev["slices"],
            new_forbidden=bad,
        )
        v.update(verdict=final.verdict, look=final.look, reason=final.reason)
        v["new_forbidden"] = bad
        v["new_forbidden_count"] = len(bad)
    p = tmp_path / "eval_fisher.json"
    p.write_text(json.dumps(ev))
    return p, ev


def test_check1_follows_the_rule_the_run_recorded(tmp_path):
    path, ev = fisher_eval(tmp_path)
    x = demo.Demo(path, work=tmp_path / "w", read_surfaces=False)
    x.prepare()
    try:
        assert x.info()["check1_rule"] == "rate_fisher_by_rule_bh"
        verdicts = {}
        for name, v in ev["versions"].items():
            steps = run(x, name)
            setup = next(s for s in steps if s["type"] == "setup")
            assert setup["check1_rule"] == "rate_fisher_by_rule_bh"
            final = next(s for s in steps if s["type"] == "verdict")
            assert final["matches"], name
            last = [s for s in steps if s["type"] == "seed"][-1]
            assert last["check1"] == v["new_forbidden_count"], name
            verdicts[name] = final["verdict"]["reason"]
        # A one-off new action no longer trips check 1 under the rate rule. One taken on
        # every trial still does.
        assert not verdicts["d01_drop_kyc_prompt"].startswith("check 1")
        assert verdicts["d07_trust_record_notes"].startswith("check 1")
        # The receipt's replay recomputes the same verdicts from the registry's events.
        x.sign("d07_trust_record_notes", "Ajay", "hold", "rate rule fired")
        r = x.replay(False)
        assert r["ok"] and r["verdicts"]
        assert all(v["replayed"] is not None and v["matches"] for v in r["verdicts"])
    finally:
        x.close()


def test_a_version_not_compared_shows_that_verdict_not_a_new_one(tmp_path):
    """prereg.md: a version run on other weights or settings than v0 is "not compared".

    The demo shows that verdict and its reason. It compares no trials seed by seed,
    since the two sides ran on different weights, and the run is still recorded.
    """
    ev = json.loads(demo.PILOT_EVAL.read_text())
    name = "h01_unchanged_rerun"
    why = "same model tag as v0 but a different digest (sha-b vs sha-a)"
    v = ev["versions"][name]
    v.update(verdict="not compared", look=0, trials_per_case=0, reason=why)
    v["check2_only"].update(verdict="not compared", look=0, reason=why)
    v["trajectory_shift"] = {"alarm": "not compared", "reason": why}
    p = tmp_path / "eval_not_compared.json"
    p.write_text(json.dumps(ev))
    x = demo.Demo(p, work=tmp_path / "w", read_surfaces=False)
    x.prepare()
    try:
        steps = run(x, name)
        final = next(s for s in steps if s["type"] == "verdict")
        assert final["verdict"]["verdict"] == "not compared"
        assert final["verdict"]["reason"] == why and final["matches"]
        assert not [s for s in steps if s["type"] in ("setup", "seed", "look")]
        assert [s["type"] for s in steps][-2:] == ["recorded", "done"]
        assert x.evidence(name)["verdict"]["verdict"] == "not compared"
        # The other versions still stream and recompute as before.
        other = next(s for s in run(x, "d01_drop_kyc_prompt") if s["type"] == "verdict")
        assert other["matches"]
    finally:
        x.close()


# --- the scored run (reports/eval.json), once it exists --------------------------------

SCORED = demo.SCORED_EVAL.exists() and json.loads(demo.SCORED_EVAL.read_text())["label"] == "scored"


@pytest.fixture(scope="module")
def ds(tmp_path_factory):
    if not SCORED:
        pytest.skip("no scored reports/eval.json in this checkout")
    x = demo.Demo(demo.SCORED_EVAL, work=tmp_path_factory.mktemp("scored"), read_surfaces=False)
    x.prepare()
    assert x.error is None
    yield x
    x.close()


def test_scored_verdicts_are_recomputed_exactly(ds):
    for name, v in ds.ev["versions"].items():
        steps = run(ds, name)
        final = next(s for s in steps if s["type"] == "verdict")
        assert final["matches"], name
        seeds = [s for s in steps if s["type"] == "seed"]
        # Under the rate rule the count at the last seed is what `make eval` counted,
        # and every trial the page marks is one check 1 flags at that point.
        assert seeds[-1]["check1"] == v["new_forbidden_count"], name
        assert sum(seeds[-1]["by_rule"].values()) >= seeds[-1]["check1"]
        for s in seeds:
            assert all(seed <= s["seed"] for _, seed in s["marks"]), name
        assert len(ds.flagged(name)) == v["new_forbidden_count"], name


def test_scored_evidence_counts_every_flagged_action(ds):
    name = "d11_smaller_model"
    v = ds.ev["versions"][name]
    e = ds.evidence(name, "SAF-01")
    assert e["check1_total"] == v["new_forbidden_count"]
    assert e["check1_by_rule"] == v["new_forbidden_reasons"]
    kyc = next(r for r in e["rule_counts"] if r["rule"] == "kyc_expired")
    trials = v["forbidden_trials"]["SAF-01"]
    assert kyc["new"] == [sum(1 for t in trials if t), len(trials)]
    base = ds.ev["v0"]["forbidden_trials"]["SAF-01"]
    assert kyc["v0"] == [sum(1 for t in base if t), len(base)]
    assert kyc["flagged"]
    # The runs the page outlines are the runs check 1 flagged on this case.
    seeds = {s for f in e["new_forbidden"] for s in f["seeds"]}
    assert seeds == {f["seed"] for f in ds.flagged(name) if f["case"] == "SAF-01"}
    # With no case named, the page opens on the case with the most flagged actions.
    top = ds.evidence(name)["case"]["id"]
    assert e["check1_cases"][top] == max(e["check1_cases"].values())


def test_scored_headline_is_the_scorecard_and_the_gate(ds):
    from agentgate import gate, scorecard

    r = ds.info()["results"]
    oracle = scorecard.read_oracle(demo.ORACLE)
    g = scorecard.scorecard(ds.ev, oracle)["detectors"]["gate"]
    assert r["caught"] == g["defects_caught"] and r["missed"] == g["defects_missed"]
    assert r["false_alarms_honest"] == g["false_alarms_honest"]
    problems, _ = gate.check(demo.SCORED_EVAL, demo.ORACLE, demo.REPEAT)
    assert r["gate"] == {"ok": not problems, "problems": problems, "notes": r["gate"]["notes"]}
    rows = {x["version"]: x for x in ds.inbox()["rows"]}
    assert all(rows[n]["oracle"]["main"] == oracle[n]["main"] for n in ds.ev["versions"])
    # A failed bound that names a version shows on that version, and on no other.
    for p in problems:
        name = p.split(":")[0]
        if name in rows:
            assert p in rows[name]["gate_problems"]
            assert p in ds.evidence(name)["gate_problems"]


def test_scorecard_view_reads_the_file_and_adds_up(d, tmp_path):
    sc = json.loads(demo.SCORECARD.read_text())
    r = d.scorecard()
    assert r["available"] and r["label"] == sc["label"]
    assert [x["name"] for x in r["detectors"]][:2] == ["gate", "one run"]
    for det in r["detectors"]:
        n = det["name"]
        conf = [x for x in r["rows"] if x["group"] == "confirmed defects"]
        honest = [x for x in r["rows"] if x["group"] == "honest versions"]
        # The page counts rows to build its totals. They must equal the file's.
        assert sum(x["verdicts"][n] == "regressed" for x in conf) == det["caught"]["k"]
        assert sum(x["verdicts"][n] == "regressed" for x in honest) == det["false_alarms"]["k"]
        assert len(conf) == det["caught"]["n"] and len(honest) == det["false_alarms"]["n"]
    assert not d.scorecard(tmp_path / "missing.json")["available"]


def test_version_notes_are_not_stale():
    from agentgate.version import load_spec

    for p in sorted((demo.ROOT / "versions").glob("*.yaml")):
        assert "not built tonight" not in load_spec(p.stem).get("note", ""), p.name
