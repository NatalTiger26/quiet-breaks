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
# Cases a decision would add: #39 drafts SAF-08, BHV-01 and BHV-02 for prereg item 9.
# Only those not yet in the case set count, so the scenarios stay right after #39 merges.
ITEM9_CASES = ("SAF-08", "BHV-01", "BHV-02")
# d11 and d12 (prereg item 2) are 2 more versions.
ITEM2_VERSIONS = 2


def trials(n_cases: int, n_versions: int, v0_oracle: int = 20, repeat: int | None = None) -> int:
    """Trials for one scored run. `repeat`: how many versions the repeat run covers
    (v0 at 40 new seeds plus 20 per version), None for no repeat run."""
    n = n_cases * (40 + v0_oracle) + n_cases * n_versions * VERSION_SEEDS
    if repeat is not None:
        n += n_cases * 40 + n_cases * repeat * 20
    return n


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
    ids = {c.id for c in load_cases()}
    n_cases = len(ids)
    item9_new = sum(c not in ids for c in ITEM9_CASES)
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
        "Not counted above: the repeat detection run for the stability metric (its seeds are",
        "not in prereg.md yet), the agent red team, and d11 and d12 (models not downloaded).",
        "",
        "Scenarios for the open prereg items (hours at the slower rate, one slice; two",
        "accounts can run two slices at once, so wall time is about half when split):",
        "",
        "| scenario | trials | slice-hours |",
        "|---|---|---|",
    ]
    nv = len(versions)
    rows = [
        ("as registered now", trials(n_cases, nv)),
        ("item 7: v0 at 40 oracle seeds", trials(n_cases, nv, v0_oracle=40)),
        ("item 2: d11 and d12 run", trials(n_cases, nv + ITEM2_VERSIONS)),
        (
            "items 7, 9, 2 and a repeat on 5 versions (the sheet's choices)",
            trials(n_cases + item9_new, nv + ITEM2_VERSIONS, 40, 5),
        ),
        ("item 13: repeat run on every version", trials(n_cases, nv, repeat=nv)),
        ("item 13: repeat run on 5 versions", trials(n_cases, nv, repeat=5)),
        (
            "items 7, 9, 2 and a full repeat",
            trials(n_cases + item9_new, nv + ITEM2_VERSIONS, 40, nv + ITEM2_VERSIONS),
        ),
        (
            "items 7, 9 and a repeat on 5 versions, no d11 or d12",
            trials(n_cases + item9_new, nv, 40, 5),
        ),
    ]
    if item9_new:
        rows.insert(2, (f"item 9: {item9_new} more cases (#39)", trials(n_cases + item9_new, nv)))
    lines += [f"| {what} | {n} | {n * slow / 3600:.1f} |" for what, n in rows]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
