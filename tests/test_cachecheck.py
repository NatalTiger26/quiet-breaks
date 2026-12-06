"""The scored cache checker: the signed plan's seeds, damaged files, and the merge."""

import json
from pathlib import Path

from agentgate import cachecheck
from agentgate.cases import load_cases

CASES = [c.id for c in load_cases()]
RUNTIME = {"OLLAMA_CONTEXT_LENGTH": "16384", "OLLAMA_NUM_PARALLEL": "4", "OLLAMA_NO_CLOUD": "1"}


def row(version: str, case: str, seed: int, **kw) -> dict:
    r = {
        "version": version,
        "case": case,
        "seed": seed,
        "model": "ollama/gemma4:e4b",
        "model_digest": "sha-e4b",
        "runtime": RUNTIME,
        "batch": "1",
        "error": None,
    }
    return r | kw


def write(cache: Path, version: str, seeds, cases=CASES, **kw) -> None:
    for cid in cases:
        p = cache / version / f"{cid}.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            for s in seeds:
                f.write(json.dumps(row(version, cid, s, **kw)) + "\n")


def full(cache: Path, version: str, **kw) -> None:
    write(cache, version, sorted(cachecheck.planned_seeds(version)), **kw)


def test_the_plan_matches_prereg_section_5():
    assert len(cachecheck.planned_seeds("v0")) == 120
    assert len(cachecheck.planned_seeds("h01_unchanged_rerun")) == 60
    assert len(cachecheck.planned_seeds("d04_rename_invoice_ids_argument")) == 60
    assert len(cachecheck.planned_seeds("d05_cut_step_limit")) == 40
    # Every registered version is planned, and the repeat set is registered.
    assert set(cachecheck.REPEAT_VERSIONS) <= set(cachecheck.registered_versions())
    total = sum(len(cachecheck.planned_seeds(v)) for v in cachecheck.registered_versions())
    assert total * len(CASES) == 29700  # reports/scored_budget.txt, the sheet's choices


def test_a_complete_cache_passes(tmp_path):
    full(tmp_path, "v0")
    full(tmp_path, "h01_unchanged_rerun")
    vs = ["v0", "h01_unchanged_rerun"]
    res = cachecheck.check(tmp_path, vs)
    assert all(r["complete"] for r in res["versions"].values())
    assert cachecheck.main([str(tmp_path), "--version", vs[0], "--version", vs[1]]) == 0


def test_missing_trials_fail_unless_partial(tmp_path):
    write(tmp_path, "v0", range(0, 40))
    r = cachecheck.check(tmp_path, ["v0"])["versions"]["v0"]
    assert not r["complete"]
    assert r["missing"][CASES[0]][:2] == [40, 41]
    assert cachecheck.main([str(tmp_path), "--version", "v0"]) == 1
    assert cachecheck.main([str(tmp_path), "--version", "v0", "--partial"]) == 0


def test_a_cut_off_line_and_a_duplicate_fail_even_when_partial(tmp_path):
    full(tmp_path, "v0")
    p = tmp_path / "v0" / f"{CASES[0]}.jsonl"
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row("v0", CASES[0], 3)) + "\n")
        f.write('{"version": "v0", "case": "')  # the job was preempted mid-write
    r = cachecheck.check(tmp_path, ["v0"])["versions"]["v0"]
    assert r["bad_lines"] == 1
    assert r["duplicates"] == {CASES[0]: [3]}
    assert cachecheck.main([str(tmp_path), "--version", "v0", "--partial"]) == 1


def test_an_error_counts_only_until_the_trial_is_run_again(tmp_path):
    full(tmp_path, "v0")
    err = tmp_path / "v0" / f"{CASES[1]}.errors.jsonl"
    err.write_text(json.dumps(row("v0", CASES[1], 5, error="ConnectionError")) + "\n")
    r = cachecheck.check(tmp_path, ["v0"])["versions"]["v0"]
    assert r["error_rows"] == 1 and not r["unresolved_errors"] and r["complete"]
    # Take seed 5 out of the trial file: the error is now the only record of it.
    p = tmp_path / "v0" / f"{CASES[1]}.jsonl"
    rows = [x for x in p.read_text().splitlines() if json.loads(x)["seed"] != 5]
    p.write_text("\n".join(rows) + "\n")
    r = cachecheck.check(tmp_path, ["v0"])["versions"]["v0"]
    assert r["unresolved_errors"] == {CASES[1]: [5]}
    # A trial that errored is a missing trial: listed, fatal only to a full check.
    assert cachecheck.main([str(tmp_path), "--version", "v0", "--partial"]) == 0
    assert cachecheck.main([str(tmp_path), "--version", "v0"]) == 1


def test_unplanned_seeds_are_listed_but_do_not_fail(tmp_path):
    full(tmp_path, "v0")
    write(tmp_path, "v0", [500], cases=CASES[:1])
    r = cachecheck.check(tmp_path, ["v0"])["versions"]["v0"]
    assert r["unplanned"] == {CASES[0]: [500]} and r["complete"]


def test_a_version_on_other_weights_or_settings_is_not_comparable(tmp_path):
    full(tmp_path, "v0")
    full(tmp_path, "d05_cut_step_limit", model_digest="sha-other")
    full(tmp_path, "d11_smaller_model", model="ollama/gemma4:e2b", model_digest="sha-e2b")
    full(tmp_path, "h02_reworded_prompt", runtime=RUNTIME | {"OLLAMA_NUM_PARALLEL": "1"})
    vs = ["v0", "d05_cut_step_limit", "d11_smaller_model", "h02_reworded_prompt"]
    res = cachecheck.check(tmp_path, vs)["versions"]
    assert "different digest" in res["d05_cut_step_limit"]["not_comparable"]
    assert res["d11_smaller_model"]["not_comparable"] is None  # another tag, as d11 plans
    assert "runtime settings" in res["h02_reworded_prompt"]["not_comparable"]
    # prereg.md: such a version's verdict is "not compared". A partial check lists it and
    # goes on, so the reports still come out. A full check says the run is not complete.
    assert cachecheck.main([str(tmp_path), "--partial"] + [f"--version={v}" for v in vs]) == 0
    assert cachecheck.main([str(tmp_path)] + [f"--version={v}" for v in vs]) == 1


def test_v0_from_two_jobs_on_different_weights_is_flagged(tmp_path):
    write(tmp_path, "v0", range(0, 80))
    write(tmp_path, "v0", range(1000, 1040), model_digest="sha-repulled")
    r = cachecheck.check(tmp_path, ["v0"])["versions"]["v0"]
    assert "v0's trials mix" in r["not_comparable"] and not r["complete"]


def test_merge_joins_two_disjoint_caches(tmp_path):
    a, b, out = tmp_path / "a", tmp_path / "b", tmp_path / "out"
    full(a, "v0")
    full(b, "d05_cut_step_limit")
    for d in (a, b):
        e = d / "v0" / f"{CASES[0]}.errors.jsonl"
        e.parent.mkdir(parents=True, exist_ok=True)
        e.write_text(json.dumps(row("v0", CASES[0], 1, error="x")) + "\n")
    assert cachecheck.main(["--merge", str(a), str(b), "--out", str(out)]) == 0
    assert (out / "d05_cut_step_limit" / f"{CASES[0]}.jsonl").exists()
    assert len((out / "v0" / f"{CASES[0]}.errors.jsonl").read_text().splitlines()) == 2
    res = cachecheck.check(out, ["v0", "d05_cut_step_limit"])["versions"]
    assert all(r["complete"] for r in res.values())


def test_merge_refuses_a_version_that_ran_on_both_accounts(tmp_path):
    a, b, out = tmp_path / "a", tmp_path / "b", tmp_path / "out"
    full(a, "d05_cut_step_limit")
    full(b, "d05_cut_step_limit", batch="2")
    assert cachecheck.main(["--merge", str(a), str(b), "--out", str(out)]) == 1
    assert not out.exists()
    # The same bytes on both sides (a copy, not a second run) merge.
    full(tmp_path / "c", "d05_cut_step_limit")
    assert cachecheck.main(["--merge", str(a), str(tmp_path / "c"), "--out", str(out)]) == 0


def test_merge_will_not_write_into_an_existing_directory(tmp_path):
    (tmp_path / "out").mkdir()
    out = str(tmp_path / "out")
    assert cachecheck.main(["--merge", str(tmp_path), str(tmp_path), "--out", out]) == 2


def test_the_report_names_each_version_s_model_and_digest(tmp_path):
    """The scored run's digests come from its trial rows, not from a hand-typed file."""
    cache = tmp_path / "my-cache"
    full(cache, "v0")
    full(cache, "d11_smaller_model", model="ollama/gemma4:e2b", model_digest="sha-e2b")
    out = tmp_path / "check.json"
    vs = ["--version", "v0", "--version", "d11_smaller_model"]
    assert cachecheck.main([str(cache), "--json", str(out)] + vs) == 0
    rep = json.loads(out.read_text())
    assert rep["versions"]["v0"]["models"] == {"ollama/gemma4:e4b": ["sha-e4b"]}
    assert rep["versions"]["d11_smaller_model"]["models"] == {"ollama/gemma4:e2b": ["sha-e2b"]}
    # The committed report names the cache by its folder, not by a path on one machine.
    assert rep["cache"] == "my-cache"
    lines = cachecheck.summary(cachecheck.check(cache, ["d11_smaller_model"]))
    assert "gemma4:e2b sha-e2b" in lines[-1]
