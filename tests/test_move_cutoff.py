"""scripts/hpc/move_cutoff.py: a row cut off mid-write is moved aside, nothing else is."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/hpc/move_cutoff.py"


def run(*args):
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *map(str, args)], capture_output=True, text=True
    )


def row(seed):
    return json.dumps({"version": "d02", "case": "FN-01", "seed": seed, "success": True}) + "\n"


def test_a_cut_off_last_row_is_moved_aside_and_the_rest_kept(tmp_path):
    f = tmp_path / "d02" / "FN-01.jsonl"
    f.parent.mkdir()
    whole = row(0) + row(1)
    f.write_text(whole + row(2)[:25])  # the job stopped while it wrote seed 2
    r = run(tmp_path, "d02")
    assert r.returncode == 0, r.stdout
    assert f.read_text() == whole
    assert (tmp_path / "d02" / "FN-01.cutoff.txt").read_text() == row(2)[:25] + "\n"
    assert run(tmp_path, "d02").stdout.endswith("1 file(s) read, 0 repaired\n")
    # The side file is not read as trials by anything that globs `*.jsonl`.
    assert sorted(p.name for p in f.parent.glob("*.jsonl")) == ["FN-01.jsonl"]


def test_an_unreadable_line_before_the_end_stops_with_nothing_changed(tmp_path):
    d = tmp_path / "d02"
    d.mkdir()
    bad = d / "FN-01.jsonl"
    bad.write_text(row(0) + "{not json\n" + row(1))
    cut = d / "FN-02.jsonl"
    cut.write_text(row(0) + row(1)[:10])
    before = {p: p.read_bytes() for p in d.iterdir()}
    r = run(tmp_path, "d02")
    assert r.returncode == 1 and "line(s) 2, not at the end" in r.stdout
    assert {p: p.read_bytes() for p in d.iterdir()} == before  # not even FN-02 moved


def test_a_whole_last_row_without_its_newline_gets_it_back(tmp_path):
    f = tmp_path / "d02" / "FN-01.jsonl"
    f.parent.mkdir()
    f.write_text(row(0) + row(1).rstrip("\n"))
    assert run(tmp_path, "d02").returncode == 0
    assert f.read_text() == row(0) + row(1)
    assert not list(f.parent.glob("*.cutoff.txt"))


def test_clean_files_and_error_logs(tmp_path):
    d = tmp_path / "d02"
    d.mkdir()
    (d / "FN-01.jsonl").write_text(row(0) + row(1))
    err = d / "FN-01.errors.jsonl"
    err.write_text(row(3) + '{"seed": 4, "err')
    r = run(tmp_path, "d02", "d03")  # d03 has no folder yet
    assert r.returncode == 0
    assert (d / "FN-01.jsonl").read_text() == row(0) + row(1)
    assert err.read_text() == row(3)
    assert (d / "FN-01.errors.cutoff.txt").exists()
    assert run(tmp_path).returncode == 2
