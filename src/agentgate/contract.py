"""Run the course's Lab 16 contract test against every version's own server.

    uv run python -m agentgate.contract            # writes reports/contract.csv

The test is the gate's own copy of the course's contract test (`labs/lab16/
contract_test.py`, its `mcp_connect.py` and `contracts/`), run against the version's
server. A version cannot edit the test that checks it: the red team found that the
bundle's own copy could be edited (prereg.md Section 3 item 11). The test and the server
run in a temporary copy of the bundle, with the gate's test files put over the
version's. No model is called.
"""

from __future__ import annotations

import csv
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from agentgate.version import all_specs, build_version

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/contract.csv"


# The gate's copies, from this repo (course files, PROVENANCE.md).
GATE_TEST_FILES = ("labs/lab16/contract_test.py", "labs/lab16/mcp_connect.py")
GATE_TEST_DIRS = ("labs/lab16/contracts",)


def _with_gate_test(bundle: Path) -> Path:
    """A temporary copy of the bundle with the gate's contract test files put over it."""
    out = Path(tempfile.mkdtemp(prefix="contract-run-")) / "bundle"
    shutil.copytree(bundle, out)
    for f in GATE_TEST_FILES:
        shutil.copyfile(ROOT / f, out / f)
    for d in GATE_TEST_DIRS:
        shutil.rmtree(out / d, ignore_errors=True)
        shutil.copytree(ROOT / d, out / d)
    return out


def run_contract(bundle: Path) -> tuple[int, int, str]:
    run_in = _with_gate_test(Path(bundle))
    env = {**os.environ, "PYTHONPATH": str(run_in)}
    env.pop("LAB16_SERVER", None)
    try:
        p = subprocess.run(
            [sys.executable, str(run_in / "labs/lab16/contract_test.py"), "--pack", "finance"],
            cwd=run_in,
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
    finally:
        shutil.rmtree(run_in.parent, ignore_errors=True)
    m = re.search(r"(\d+)/(\d+) checks pass", p.stdout)
    if not m:
        return 0, 0, (p.stderr or p.stdout).strip().splitlines()[-1][:200]
    fails = [ln.split()[1] for ln in p.stdout.splitlines() if ln.startswith("FAIL")]
    return int(m.group(1)), int(m.group(2)), " ".join(fails)


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="contract-"))
    rows = []
    for spec in all_specs():
        bundle, card = build_version(spec["name"], work)
        ok, total, fails = run_contract(bundle)
        rows.append([spec["name"], spec["kind"], card["digest"][:12], ok, total, fails])
        print(f"{spec['name']:40s} {ok}/{total} {fails}", flush=True)
    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["version", "kind", "card", "checks_passed", "checks_total", "failed"])
        w.writerows(rows)
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
