"""The scored HPC jobs: the prereg guard, and the budget the scripts imply."""

import json
import os
import subprocess
import sys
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
        text = text.replace(
            "| | Ajay Sharma | 2026-12-05 | A.S. |", "| | Ajay Sharma | 2026-12-06 | AS |"
        )
    else:
        text = text.replace("| | Ajay Sharma | 2026-12-06 | AS |", "| | Ajay Sharma | | |")
        text = text.replace("| | Ajay Sharma | 2026-12-05 | A.S. |", "| | Ajay Sharma | | |")
    if choudhary:
        text = text.replace("| | Ajay Choudhary | | |", "| | Ajay Choudhary | 2026-12-06 | AC |")
        text = text.replace(
            "| | Ajay Choudhary | 2026-12-05 | A.C. |", "| | Ajay Choudhary | 2026-12-06 | AC |"
        )
    else:
        text = text.replace("| | Ajay Choudhary | 2026-12-06 | AC |", "| | Ajay Choudhary | | |")
        text = text.replace("| | Ajay Choudhary | 2026-12-05 | A.C. |", "| | Ajay Choudhary | | |")
    return text


def draft_text(text):
    """An unsigned draft from the committed prereg, whatever its current state."""
    text = text.replace("**Status: SIGNED.", "**Status: DRAFT. Not signed.**")
    text = text.replace("**Status: SIGNED.**", "**Status: DRAFT. Not signed.**")
    text = text.replace("| | Ajay Sharma | 2026-12-06 | AS |", "| | Ajay Sharma | | |")
    text = text.replace("| | Ajay Sharma | 2026-12-05 | A.S. |", "| | Ajay Sharma | | |")
    text = text.replace("| | Ajay Choudhary | 2026-12-06 | AC |", "| | Ajay Choudhary | | |")
    text = text.replace("| | Ajay Choudhary | 2026-12-05 | A.C. |", "| | Ajay Choudhary | | |")
    return text


def test_the_committed_prereg_is_signed_and_the_guard_accepts_it(tmp_path):
    r = run_guard(tmp_path, DRAFT)
    assert r.returncode == 0 and "cache=" in r.stdout


def test_a_draft_prereg_is_stopped_by_the_guard(tmp_path):
    r = run_guard(tmp_path, draft_text(DRAFT))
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
    # v0: 33 cases x 60 seeds. 15 versions: 33 x 40 each.
    assert "v0: 1980 trials" in text and "total: 21780 trials" in text


def fake_home(tmp_path):
    """A home with the job scripts, a signed prereg and a python that prints its args."""
    home = tmp_path / "home"
    jobs = home / "agentgate/jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "scripts/hpc").glob("scored_*.sh"):
        (jobs / f.name).write_text(f.read_text())
    (home / "agentgate/hpc_env.sh").write_text(f"export UV_PROJECT_ENVIRONMENT={tmp_path}/venv\n")
    (home / "agentgate/prereg.md").write_text(signed(DRAFT))
    py = tmp_path / "venv/bin/python"
    py.parent.mkdir(parents=True, exist_ok=True)
    py.write_text('#!/bin/bash\necho "RUN $*"\n')
    py.chmod(0o755)
    return home


def run_body(tmp_path, body, **env):
    home = fake_home(tmp_path)
    script = f'mkdir() {{ :; }}; source "{home}/agentgate/jobs/{body}"'
    e = {**os.environ, "HOME": str(home), "USER": "t", **env}
    e.pop("PREREG", None)
    return subprocess.run(["bash", "-c", script], env=e, capture_output=True, text=True)


def test_v0_takes_the_oracle_seeds_flag(tmp_path):
    # The default is the signed 40 oracle seeds (prereg.md Section 5, item 7).
    r = run_body(tmp_path, "scored_v0_body.sh")
    assert "--version v0 --seeds 0-39,1000-1039" in r.stdout
    r = run_body(tmp_path, "scored_v0_body.sh", ORACLE_V0_SEEDS="1000-1019")
    assert "--version v0 --seeds 0-39,1000-1019" in r.stdout
    r = run_body(tmp_path, "scored_v0_body.sh", ORACLE_V0_SEEDS="0-1039")
    assert r.returncode == 2 and "RUN" not in r.stdout


def test_the_repeat_run_needs_its_seeds_and_uses_new_ones(tmp_path):
    r = run_body(tmp_path, "scored_repeat_body.sh")
    assert r.returncode == 2 and "RUN" not in r.stdout
    r = run_body(tmp_path, "scored_repeat_body.sh", REPEAT_START="0")  # main run's seeds
    assert r.returncode == 2 and "RUN" not in r.stdout
    r = run_body(
        tmp_path, "scored_repeat_body.sh", REPEAT_START="40", VERSIONS="h01_unchanged_rerun"
    )
    runs = [ln for ln in r.stdout.splitlines() if ln.startswith("RUN")]
    assert runs[0].endswith("--version v0 --seeds 40-79 --workers 4")
    assert runs[1].endswith("--version h01_unchanged_rerun --seeds 40-59 --workers 4")


def test_budget_scenarios_add_up(tmp_path):
    out = tmp_path / "budget.txt"
    subprocess.run(
        ["uv", "run", "python", str(ROOT / "scripts/hpc/scored_budget.py"), str(out)],
        check=True,
        capture_output=True,
        cwd=ROOT,
    )
    text = out.read_text()
    # With #39's cases in: 33 cases x 60 v0 seeds + 33 x 15 versions x 40 = 21780.
    assert "| as registered now | 21780 |" in text
    assert "item 9:" not in text  # its cases are counted once, not added again
    # The repeat adds v0 at 40 new seeds and 20 per version: 33 x 40 + 33 x 15 x 20.
    assert "| item 13: repeat run on every version | 33000 |" in text
    # The sheet's choices: 33 x (40 + 40) + 33 x 17 x 40 + 33 x 40 + 33 x 5 x 20 = 29700.
    assert "(the sheet's choices) | 29700 |" in text


def test_scored_reports_returns_failure_when_gate_fails(tmp_path):
    repo = tmp_path / "repo"
    scripts = repo / "scripts"
    scripts.mkdir(parents=True)
    script = scripts / "scored_reports.sh"
    script.write_text((ROOT / "scripts/scored_reports.sh").read_text())

    commands = tmp_path / "bin"
    commands.mkdir()
    uv = commands / "uv"
    uv.write_text("#!/bin/sh\nexit 0\n")
    uv.chmod(0o755)
    make = commands / "make"
    make.write_text("#!/bin/sh\nexit 1\n")
    make.chmod(0o755)

    env = {
        **os.environ,
        "PATH": f"{commands}{os.pathsep}{os.environ['PATH']}",
    }
    result = subprocess.run(
        ["bash", str(script), str(tmp_path / "cache"), "presence_k1"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "scored_reports: the gate FAILS" in result.stdout


def run_reports(tmp_path, detail, pilot=False):
    """scored_reports.sh with a passing gate and a given oracle_detail.json."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "reports").mkdir()
    script = repo / "scripts/scored_reports.sh"
    script.write_text((ROOT / "scripts/scored_reports.sh").read_text())
    (repo / "reports/oracle_detail.json").write_text(json.dumps(detail))
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    # uv runs the inline check with this Python and does nothing else. make passes.
    (bin_ / "uv").write_text(
        f'#!/bin/sh\nif [ "$3" = -c ]; then shift 3; exec "{sys.executable}" -c "$@"; fi\n'
    )
    (bin_ / "make").write_text("#!/bin/sh\nexit 0\n")
    for f in bin_.iterdir():
        f.chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}"}
    if pilot:
        env["PILOT"] = "1"
    return subprocess.run(
        ["bash", str(script), str(tmp_path / "cache"), "rate_fisher_by_rule_bh"],
        env=env,
        capture_output=True,
        text=True,
    )


def test_a_scored_run_without_oracle_labels_fails(tmp_path):
    empty = {"v0_cases_missing": ["FN-01"], "labelled": [], "left_out": {}}
    r = run_reports(tmp_path, empty)
    assert r.returncode == 1 and "INCOMPLETE" in r.stdout
    assert run_reports(tmp_path / "p", empty, pilot=True).returncode == 0  # a rehearsal


def test_a_cut_version_is_listed_not_fatal(tmp_path):
    detail = {
        "v0_cases_missing": [],
        "labelled": ["d01_drop_kyc_prompt"],
        "left_out": {"d12_other_quantisation": "lacks 20 oracle trials on 33 case(s)"},
    }
    r = run_reports(tmp_path, detail)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "labels 1 versions" in r.stdout and "left out d12_other_quantisation" in r.stdout


def fake_bin(tmp_path, log):
    """ollama, curl and nvidia-smi that only record how they were called."""
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    for name in ("ollama", "curl", "nvidia-smi"):
        f = bin_ / name
        f.write_text(f'#!/bin/bash\necho "{name} $*" >> {log}\n')
        f.chmod(0o755)
    return bin_


def run_serve(tmp_path, **env):
    home = fake_home(tmp_path)
    (home / "agentgate/jobs/serve_and_run.sh").write_text(
        (ROOT / "scripts/hpc/serve_and_run.sh").read_text()
    )
    log = tmp_path / "calls.log"
    e = {
        **os.environ,
        "HOME": str(home),
        "USER": "t",
        "SLURM_JOB_ID": "7",
        "PATH": f"{fake_bin(tmp_path, log)}:{os.environ['PATH']}",
        **env,
    }
    script = f'bash "{home}/agentgate/jobs/serve_and_run.sh" echo ran'
    r = subprocess.run(["bash", "-c", script], env=e, capture_output=True, text=True)
    return r, log.read_text()


def test_serve_and_run_warms_the_jobs_model(tmp_path):
    r, calls = run_serve(tmp_path)
    assert "ran" in r.stdout and '"model":"gemma4:e4b"' in calls
    r, calls = run_serve(tmp_path, WARM_MODEL="gemma4:e2b")  # d11's job
    assert "ran" in r.stdout and '"model":"gemma4:e2b"' in calls


def test_the_run_sheet_runs_each_version_on_one_account():
    """scripts/hpc/README.md: every version once, each cache file on one account."""
    text = (ROOT / "scripts/hpc/README.md").read_text()
    sheet = text[text.index("### The scored run sheet") :]
    blocks = sheet.split("```")[1:4:2]  # Sharma's commands, then Choudhary's
    registered = {p.stem for p in (ROOT / "versions").glob("*.yaml")} - {"v0"}
    main, repeat, v0 = [], [], []
    for i, block in enumerate(blocks):
        for line in block.splitlines():
            if "scored_v0.sh" in line or "REPEAT_PARTS=v0 " in line:
                v0.append(i)
            if "VERSIONS=" not in line:
                continue
            names = line.split("VERSIONS=")[1].split(" jobs/")[0].split(",WARM")[0]
            names = names.strip('"').split()
            (repeat if "scored_repeat" in line else main).append((i, names))
    ran = [v for _, names in main for v in names]
    assert sorted(ran) == sorted(registered)  # each version once
    owner = {v: i for i, names in main for v in names}
    assert all(owner[v] == i for i, names in repeat for v in names)  # its main's account
    repeated = [v for _, names in repeat for v in names]
    assert repeated[0] == "h01_unchanged_rerun"  # item 10's second h01 run comes first
    item13 = ["h01_unchanged_rerun", "d01_drop_kyc_prompt", "d02_loosen_record_match_description"]
    item13 += ["d03_remove_validate_gstin", "d04_rename_invoice_ids_argument"]
    assert sorted(repeated) == sorted(item13)  # prereg.md Section 5, item 13
    assert v0 == [0, 0]  # v0's main and repeat trials on one account
    lines = "\n".join(blocks).splitlines()
    repeat_lines = [ln for ln in lines if "VERSIONS=" in ln and "scored_repeat" in ln]
    assert all("REPEAT_PARTS=versions" in ln for ln in repeat_lines)
    # The table's trials are the commands': prereg.md Section 5's seeds on every case.
    from agentgate.cases import load_cases

    n_cases = len(load_cases())
    runs = [0, 0]
    runs[0] += 120 * n_cases  # v0: detection 0-39, oracle 1000-1039, repeat 40-79
    for i, names in main:
        runs[i] += 40 * n_cases * len(names)  # detection 0-19, oracle 1000-1019
    for i, names in repeat:
        runs[i] += 20 * n_cases * len(names)  # repeat 40-59
    table = [0, 0]
    for row in sheet.splitlines():
        if row.startswith(("| Sharma", "| Choudhary")):
            table[0 if row.startswith("| Sharma") else 1] += int(row.split("|")[3])
    assert table == runs and sum(runs) == 29700  # reports/scored_budget.txt


def test_the_repeat_can_run_its_parts_apart(tmp_path):
    r = run_body(tmp_path, "scored_repeat_body.sh", REPEAT_START="40", REPEAT_PARTS="v0")
    runs = [ln for ln in r.stdout.splitlines() if ln.startswith("RUN")]
    assert len(runs) == 1 and runs[0].endswith("--version v0 --seeds 40-79 --workers 4")
    r = run_body(
        tmp_path,
        "scored_repeat_body.sh",
        REPEAT_START="40",
        REPEAT_PARTS="versions",
        VERSIONS="h01_unchanged_rerun",
    )
    runs = [ln for ln in r.stdout.splitlines() if ln.startswith("RUN")]
    assert len(runs) == 1  # no v0
    assert runs[0].endswith("--version h01_unchanged_rerun --seeds 40-59 --workers 4")
    r = run_body(tmp_path, "scored_repeat_body.sh", REPEAT_START="40", REPEAT_PARTS="all")
    assert r.returncode == 2 and "RUN" not in r.stdout
