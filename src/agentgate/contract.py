"""Run the course's Lab 16 contract test against every version's own server.

    uv run python -m agentgate.contract            # writes reports/contract.csv

The contract test is the bundle's own copy of `labs/lab16/contract_test.py`, run
inside the built bundle, so it talks to that version's server. No model is called.
"""

from __future__ import annotations

import csv
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from agentgate.version import all_specs, build_version

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/contract.csv"


def run_contract(bundle: Path) -> tuple[int, int, str]:
    env = {**os.environ, "PYTHONPATH": str(bundle)}
    env.pop("LAB16_SERVER", None)
    p = subprocess.run(
        [sys.executable, str(bundle / "labs/lab16/contract_test.py"), "--pack", "finance"],
        cwd=bundle,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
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
