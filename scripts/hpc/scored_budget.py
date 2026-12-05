"""How many trials the scored run needs, and how long it should take on one GPU slice.

    uv run python scripts/hpc/scored_budget.py        # reports/scored_budget.txt

The trial counts come from prereg.md's seeds (v0: detection 0-39 and oracle 1000-1019;
every other version: detection 0-19 and oracle 1000-1019), the case set, and the version
list in scripts/hpc/scored_ver_body.sh. The time is a PROJECTION from the HPC pilot: wall
seconds per trial in each pilot job (reports/pilot/jobs.txt and the trial counts in
reports/pilot/eval.json). It counts every trial as new. The scored run uses a new cache,
so none of the pilot's trials are reused.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from agentgate.cases import load_cases

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "reports/pilot"
V0_SEEDS = 40 + 20
VERSION_SEEDS = 20 + 20


def job_seconds(name: str) -> int:
    """Elapsed wall seconds of one pilot job, from sacct's output in jobs.txt."""
    line = next(ln for ln in (PILOT / "jobs.txt").read_text().splitlines() if name in ln)
    h, m, s = (int(x) for x in re.findall(r"(\d+):(\d+):(\d+)\s*$", line)[0])
    return 3600 * h + 60 * m + s


def job_slice(name: str) -> str:
    line = next(ln for ln in (PILOT / "jobs.txt").read_text().splitlines() if name in ln)
    m = re.search(r"gres/gpu:([\w.]+)=", line)
    return m.group(1) if m else "unknown"


def default_versions() -> list[str]:
    body = (ROOT / "scripts/hpc/scored_ver_body.sh").read_text()
    return re.search(r'VERSIONS=\$\{VERSIONS:-"([^"]+)"\}', body).group(1).split()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = Path(argv[0]) if argv else ROOT / "reports/scored_budget.txt"
    ev = json.loads((PILOT / "eval.json").read_text())
    n_cases = len(load_cases())
    v0_trials = ev["v0"]["cost"]["trials"]
    ver_trials = sum(v["cost"]["trials"] for v in ev["versions"].values())
    rates = {
        "v0 job": job_seconds("gate-pilot-v0") / v0_trials,
        "versions job": job_seconds("gate-pilot-ver") / ver_trials,
    }
    slow = max(rates.values())
    versions = default_versions()
    plan = [("v0", n_cases * V0_SEEDS)] + [(v, n_cases * VERSION_SEEDS) for v in versions]
    total = sum(n for _, n in plan)
    lines = [
        "Scored-run budget. Written by scripts/hpc/scored_budget.py (PROJECTION from the pilot)",
        "",
        f"cases: {n_cases}. v0: {V0_SEEDS} seeds per case. Each version: {VERSION_SEEDS}.",
        f"versions in scripts/hpc/scored_ver_body.sh: {len(versions)}",
        "",
        f"wall seconds per trial in the pilot, 4 workers on one {job_slice('gate-pilot-v0')} slice",
        "(the scored jobs ask for a 1g.24gb slice, whose rate is not measured):",
        *(f"  {k}: {r:.2f}" for k, r in rates.items()),
        "",
        f"v0: {plan[0][1]} trials, about {plan[0][1] * slow / 3600:.1f} h at the slower rate",
        f"each version: {n_cases * VERSION_SEEDS} trials, about "
        f"{n_cases * VERSION_SEEDS * slow / 3600:.1f} h",
        f"total: {total} trials, about {total * slow / 3600:.1f} h of one slice "
        f"({total * min(rates.values()) / 3600:.1f} h at the faster rate)",
        "",
        "Not counted: the repeat detection run for the stability metric (its seeds are not",
        "in prereg.md yet), the agent red team, and d11 and d12 (models not downloaded).",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
