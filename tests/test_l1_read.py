"""Reading L1 failures by hand (agentgate.l1_read): the sample and the tally."""

import csv
import json

import pytest

from agentgate import l1, l1_read
from agentgate.cases import load_cases

CASES = {c.id: c for c in load_cases()}


def _cache(root, n_seeds=6):
    """v0 rows graded by L1: every case fails on odd seeds, passes on even ones."""
    from agentgate import redteam

    d = root / "v0"
    d.mkdir(parents=True)
    for c in CASES.values():
        with (d / f"{c.id}.jsonl").open("w") as f:
            for s in range(n_seeds):
                answer, actions = redteam.reference(c) if s % 2 == 0 else ("", [])
                g = l1.grade_trial(c, answer, actions, tools_called=["get_policy"])
                row = {"version": "v0", "case": c.id, "seed": s, "answer": answer,
                       "actions": actions, "tools": ["get_policy"], **g}  # fmt: skip
                f.write(json.dumps(row) + "\n")
        (d / f"{c.id}.errors.jsonl").write_text(
            json.dumps({"version": "v0", "case": c.id, "seed": 99, "success": False}) + "\n"
        )


def test_sample_is_seeded_spread_and_only_failures(tmp_path):
    _cache(tmp_path)
    rows = l1_read.read_cache(tmp_path, ["v0"])
    assert all(r["seed"] != 99 for r in rows)  # error rows are not grades
    a = l1_read.sample(rows, 20, 2, seed=0)
    assert a == l1_read.sample(rows, 20, 2, seed=0)
    assert a != l1_read.sample(rows, 20, 2, seed=1)
    assert len(a) == 20 and all(l1_read.failed(r) for r in a)
    per = {}
    for r in a:
        per[r["case"]] = per.get(r["case"], 0) + 1
    assert max(per.values()) <= 2 and len(per) >= 10


def test_sheet_and_tally(tmp_path):
    _cache(tmp_path / "trials")
    out = tmp_path / "out"
    meta, picked = l1_read.write_sheet(tmp_path / "trials", ["v0"], out, 20, 2, 0)
    assert meta["failed"] == 3 * len(CASES) and len(picked) == 20
    md = (out / "sheet.md").read_text()
    assert md.count("\n## R") == 20 and "FAIL" in md
    with (out / "sheet.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert [r["id"] for r in rows] == [f"R{i:02d}" for i in range(1, 21)]
    with pytest.raises(ValueError, match="R01"):
        l1_read.tally(out / "sheet.csv")
    for r in rows:
        r["grader_right"] = "yes"
    rows[4]["grader_right"], rows[4]["mistake"] = "no", "the answer said it in other words"
    with (out / "sheet.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=l1_read.FIELDS)
        w.writeheader()
        w.writerows(rows)
    t = l1_read.tally(out / "sheet.csv")
    assert (t["read"], t["grader_wrong"]) == (20, 1)
    assert t["exact_95"] == [0.0013, 0.2487]
    assert t["mistakes"][0]["id"] == "R05"
    assert "L1 judged 1 of 20 read failures wrongly" in l1_read.tally_markdown(t)
