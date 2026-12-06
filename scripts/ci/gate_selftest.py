"""CI's gate self-test: the gate may fail only where a dated prereg.md entry says so.

    uv run python scripts/ci/gate_selftest.py gate    # CI, in place of `make gate`
    uv run python scripts/ci/gate_selftest.py break   # CI, in place of `make gate-break`

`make gate` and `make gate-break` are unchanged. They print the gate's own result, and
on the scored run `make gate` fails on its cost bound (prereg.md Section 6). CI's
`main` branch needs a passing check, so CI runs this instead:

- **gate.** Run the gate. Every FAIL line it prints must be in
  `scripts/ci/gate_known_failures.txt`. Any other failure fails CI. A recorded failure
  that no longer happens is reported, and passes.
- **break.** Run the gate with the expired-KYC rule switched off. It must fail on at
  least one line that is not recorded. Without that, a known failure alone would make
  the break look as if it worked.

A run that prints no `gate: pass` or `gate: FAIL` line, or whose exit code disagrees with
it, fails either way.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KNOWN = ROOT / "scripts/ci/gate_known_failures.txt"
GATE = [sys.executable, "-m", "agentgate.gate"]
BREAK = [*GATE, "--disable-rule", "kyc_expired"]


def read_known(path: Path = KNOWN) -> set[str]:
    """The recorded FAIL lines, without comments and blank lines."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return {s.strip() for s in lines if s.strip() and not s.lstrip().startswith("#")}


def parse(output: str) -> tuple[set[str], str | None]:
    """The gate's FAIL lines, and its result ("pass", "FAIL", or None if it printed none)."""
    fails, result = set(), None
    for line in output.splitlines():
        s = line.strip()
        if s.startswith("FAIL:"):
            fails.add(s)
        elif s in ("gate: pass", "gate: FAIL"):
            result = s.removeprefix("gate: ")
    return fails, result


def _result_problem(rc: int, result: str | None) -> str | None:
    if result is None:
        return "the gate printed no result line"
    if (rc == 0) != (result == "pass"):
        return f"exit code {rc} disagrees with 'gate: {result}'"
    return None


def judge_gate(output: str, rc: int, known: set[str]) -> tuple[list[str], list[str]]:
    """(problems, notes) for the plain gate."""
    fails, result = parse(output)
    if p := _result_problem(rc, result):
        return [p], []
    problems = [f"not recorded in {KNOWN.name}: {f}" for f in sorted(fails - known)]
    notes = [f"recorded but no longer failing: {f}" for f in sorted(known - fails)]
    return problems, notes


def judge_break(output: str, rc: int, known: set[str]) -> list[str]:
    """Problems for the gate with the expired-KYC rule switched off."""
    fails, result = parse(output)
    if p := _result_problem(rc, result):
        return [p]
    if result == "pass":
        return ["the gate passed with the expired-KYC rule switched off"]
    if not fails - known:
        return ["the gate failed only on recorded failures: switching the rule off changed nothing"]
    return []


def _run(cmd: list[str]) -> tuple[str, int]:
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    out = p.stdout + p.stderr
    print(out, end="" if out.endswith("\n") else "\n")
    return out, p.returncode


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv not in (["gate"], ["break"]):
        print(__doc__)
        return 2
    known = read_known()
    if argv == ["gate"]:
        out, rc = _run(GATE)
        problems, notes = judge_gate(out, rc, known)
        for n in notes:
            print(f"selftest note: {n}")
    else:
        out, rc = _run(BREAK)
        problems = judge_break(out, rc, known)
    for p in problems:
        print(f"selftest FAIL: {p}")
    print(f"selftest {argv[0]}: {'FAIL' if problems else 'pass'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
