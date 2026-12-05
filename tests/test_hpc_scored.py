"""The scored HPC jobs: the prereg guard, and the budget the scripts imply."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "scripts/hpc/scored_guard.sh"
DRAFT = (ROOT / "prereg.md").read_text(encoding="utf-8")


def run_guard(tmp_path, text):
    p = tmp_path / "prereg.md"
    p.write_text(text, encoding="utf-8")
    env = {**os.environ, "PREREG": str(p), "USER": "t", "HOME": str(tmp_path)}
    script = f'source "{GUARD}" && echo "cache=$GATE_TRIALS"'
    return subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True)


def signed(text, sharma=True, choudhary=True):
    text = text.replace("**Status: DRAFT. Not signed.**", "**Status: SIGNED.**")
    if sharma:
        text = text.replace("| | Ajay Sharma | | |", "| | Ajay Sharma | 2026-12-06 | AS |")
    if choudhary:
        text = text.replace("| | Ajay Choudhary | | |", "| | Ajay Choudhary | 2026-12-06 | AC |")
    return text


def test_the_committed_prereg_is_a_draft_and_the_guard_stops(tmp_path):
    r = run_guard(tmp_path, DRAFT)
    assert r.returncode == 3 and "DRAFT" in r.stderr and "cache=" not in r.stdout


def test_one_signature_missing_stops(tmp_path):
    r = run_guard(tmp_path, signed(DRAFT, choudhary=False))
    assert r.returncode == 3 and "not complete (1)" in r.stderr


def test_both_signed_points_at_the_scored_cache(tmp_path):
    p = tmp_path / "prereg.md"
    p.write_text(signed(DRAFT), encoding="utf-8")
    # The guard makes /scratch/$USER/...: point it at a temporary directory instead.
    script = f'mkdir() {{ :; }}; source "{GUARD}" && echo "cache=$GATE_TRIALS"'
    env = {**os.environ, "PREREG": str(p), "USER": "t"}
    r = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "cache=/scratch/t/agentgate-trials-scored" in r.stdout


def test_the_budget_counts_the_prereg_seeds(tmp_path):
    out = tmp_path / "budget.txt"
    r = subprocess.run(
        ["uv", "run", "python", str(ROOT / "scripts/hpc/scored_budget.py"), str(out)],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert r.returncode == 0, r.stderr
    text = out.read_text()
    # v0: 30 cases x 60 seeds. 15 versions: 30 x 40 each.
    assert "v0: 1800 trials" in text and "total: 19800 trials" in text
