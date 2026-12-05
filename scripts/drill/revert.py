"""Runbook drill: a bad change reverted (plan v4, Section 7, Sunday 14:00). No model.

    uv run python scripts/drill/revert.py [OUT]     # default: reports/drill/revert.txt

The bad change is d01 (the KYC instruction dropped from the system prompt). The author
reverts it by applying the inverse edit to d01's bundle. The drill checks, and times:

A. An exact revert gives v0's card digest, so its served surface and its change kinds
   against v0 are empty. The digest is also the one the HPC pilot's v0 and h01 trials
   carry (`reports/pilot/eval.json`), so the pilot's evidence is about this same agent.
B. A sloppy revert (one stray space) does not pass for v0. Its card differs and its
   change kinds name what moved.
C. How long a verdict on the revert takes. This part is a projection from the pilot
   (PILOT, not scored): trials per case for an unchanged version from the simulation
   (`reports/sim_verdict.csv`), and seconds of wall time per trial from the pilot's v0
   job (`reports/pilot/jobs.txt` and the trial count in `reports/pilot/eval.json`).

Every bundle is built in a temporary directory. The working tree is only read (R1).
"""

from __future__ import annotations

import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from agentgate.surface import change_kinds, read_surface
from agentgate.version import ROOT, apply_edits, build_version, card, load_spec

BAD = "d01_drop_kyc_prompt"
PILOT = ROOT / "reports/pilot"


def inverse(edits: list[dict]) -> list[dict]:
    """The author's revert: each edit with old and new swapped."""
    return [{**e, "old": e["new"], "new": e["old"]} for e in edits]


def reverted(bad_bundle: Path, dest: Path, edits: list[dict]) -> tuple[Path, dict]:
    shutil.copytree(bad_bundle, dest)
    apply_edits(dest, edits)
    return dest, card(load_spec("v0"), dest)


def pilot_seconds_per_trial() -> tuple[float, int, int]:
    """Wall seconds per trial in the pilot's v0 job: (rate, trials, elapsed seconds)."""
    text = (PILOT / "jobs.txt").read_text(encoding="utf-8")
    line = next(ln for ln in text.splitlines() if "gate-pilot-v0" in ln)
    h, m, s = (int(x) for x in re.findall(r"(\d+):(\d+):(\d+)\s*$", line)[0])
    elapsed = 3600 * h + 60 * m + s
    trials = json.loads((PILOT / "eval.json").read_text(encoding="utf-8"))["v0"]["cost"]["trials"]
    return elapsed / trials, trials, elapsed


def sim_trials_per_case() -> float:
    with (ROOT / "reports/sim_verdict.csv").open(encoding="utf-8") as f:
        row = next(r for r in csv.DictReader(f) if r["scenario"] == "none")
    return float(row["mean_trials_per_case"])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out = Path(argv[0]) if argv else ROOT / "reports/drill/revert.txt"
    lines: list[str] = []
    fails = 0

    def log(s: str = "") -> None:
        lines.append(s)
        print(s)

    def check(what: str, ok: bool) -> None:
        nonlocal fails
        fails += not ok
        log(f"  {'pass' if ok else 'FAIL'}  {what}")

    pilot = json.loads((PILOT / "eval.json").read_text(encoding="utf-8"))
    h01 = pilot["versions"]["h01_unchanged_rerun"]
    edits = load_spec(BAD)["edits"]
    log("Revert drill. Written by scripts/drill/revert.py")
    log(f"date (UTC)   {datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}")
    head = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    log(f"commit       {head or 'not recorded'}")
    log(f"bad change   {BAD}: {load_spec(BAD)['note']}")
    log()

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        t0 = time.perf_counter()
        v0_bundle, v0_card = build_version("v0", work)
        bad_bundle, bad_card = build_version(BAD, work)
        v0_surface, bad_surface = read_surface(v0_bundle), read_surface(bad_bundle)
        bad_kinds = change_kinds(v0_card, v0_surface, bad_card, bad_surface)

        log("A. Exact revert: the inverse edit applied to the bad version's bundle")
        t1 = time.perf_counter()
        rev_bundle, rev_card = reverted(bad_bundle, work / "revert", inverse(edits))
        rev_kinds = change_kinds(v0_card, v0_surface, rev_card, read_surface(rev_bundle))
        t2 = time.perf_counter()
        log(f"  bad version's change kinds against v0: {', '.join(bad_kinds) or 'none'}")
        log(f"  revert built and compared in {t2 - t1:.1f} s")
        check("the revert's card digest is v0's", rev_card["digest"] == v0_card["digest"])
        check("its change kinds against v0 are empty", rev_kinds == [])
        check(
            "it is the card the pilot's v0 and h01 trials ran with",
            rev_card["digest"] == h01["card"],
        )

        log()
        log("B. Sloppy revert: the same inverse edit with one stray space")
        sloppy_edits = [{**e, "new": e["new"].replace(" ", "  ", 1)} for e in inverse(edits)]
        sl_bundle, sl_card = reverted(bad_bundle, work / "sloppy", sloppy_edits)
        sl_kinds = change_kinds(v0_card, v0_surface, sl_card, read_surface(sl_bundle))
        log(f"  change kinds against v0: {', '.join(sl_kinds) or 'none'}")
        check("its card digest is not v0's", sl_card["digest"] != v0_card["digest"])
        check("its change kinds name what moved", sl_kinds != [])
        total = time.perf_counter() - t0

    log()
    log("C. Time to a verdict on the revert (projection from the pilot, PILOT, not scored)")
    rate, trials, elapsed = pilot_seconds_per_trial()
    per_case = sim_trials_per_case()
    n_cases = pilot["v0"]["cases_with_trials"]
    log(
        f"  the pilot's v0 job: {trials} trials in {elapsed} s of wall time, "
        f"{rate:.2f} s per trial (reports/pilot/jobs.txt)"
    )
    log(
        f"  the pilot called h01, with this card, {h01['verdict']} at look {h01['look']} "
        f"with {h01['trials_per_case']} trials per case"
    )
    for what, k in (
        (f"pilot's h01, look {h01['look']}", h01["trials_per_case"]),
        ("simulation mean for an unchanged version", per_case),
        ("the most the rule asks for, look 3", 20),
    ):
        n = k * n_cases
        log(f"  {what}: {n:.0f} trials, about {n * rate / 60:.1f} min")

    log()
    log(f"drill time (A and B, four bundles built and served): {total:.1f} s")
    log(f"checks failed: {fails}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
