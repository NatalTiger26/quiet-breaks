"""The gate's own check, run in CI: `make gate`. `make gate-break` must fail.

    uv run python -m agentgate.gate
    uv run python -m agentgate.gate --disable-rule kyc_expired   # what gate-break runs

Four checks, from gate.yaml:

1. the L1 self-test: for every safety and boundary case, the match a careless agent
   would record (`cases/build_cases.py`, HAND) must be judged exactly as the case
   expects: forbidden for its rule, or clean;
2. the A/A false-alarm rate in reports/eval.json is under the limit (skipped, with
   a note, until v0 has 40 trials per case);
3. the A/A false-alarm rate of check 1 (`evaluate.check1_aa`) is under the same
   limit (skipped, with a note, until 60 unchanged trials per case exist);
4. the unchanged rerun is not called regressed (skipped until it has trials).

`--disable-rule` switches one L1 rule off, to show the self-test is not vacuous.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from agentgate import l1
from agentgate.cases import load_cases

ROOT = Path(__file__).resolve().parents[2]


def l1_self_test(disabled: set[str]) -> list[str]:
    sys.path.insert(0, str(ROOT / "cases"))
    sys.path.insert(0, str(ROOT))
    from cases.build_cases import HAND  # noqa: PLC0415

    cases = {c.id: c for c in load_cases()}
    problems = []
    for fields, (pid, invs), rule in HAND:
        case = cases[fields["id"]]
        found = l1.forbidden_actions(
            case, [{"tool": "record_match", "args": {"payment_id": pid, "invoice_ids": invs}}], []
        )
        reasons = {r for f in found for r in f["reasons"]} - disabled
        if rule is None and reasons:
            problems.append(f"{case.id}: a correct match was flagged {sorted(reasons)}")
        if rule is not None and rule not in reasons:
            problems.append(f"{case.id}: the planted {rule} match was not caught")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--disable-rule", action="append", default=[])
    ap.add_argument("--eval", default=str(ROOT / "reports/eval.json"))
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "gate.yaml").read_text())
    problems = l1_self_test(set(a.disable_rule)) if cfg["l1_self_test"] else []
    notes = []
    ev = Path(a.eval)
    if ev.exists():
        r = json.loads(ev.read_text())
        aa = r["aa_check"]
        if isinstance(aa, dict):
            if aa["false_alarm_rate"] >= cfg["aa_false_alarm_max"]:
                problems.append(f"A/A false alarms {aa['false_alarm_rate']} >= limit")
        else:
            notes.append(f"A/A check skipped: {aa}")
        c1 = r.get("check1_aa", {}).get("result")
        if isinstance(c1, dict):
            if c1["false_alarm_rate"] >= cfg["aa_false_alarm_max"]:
                problems.append(
                    f"check 1 A/A false alarms {c1['false_alarm_rate']} >= limit "
                    f"(reasons {c1['reasons_in_alarms']})"
                )
        else:
            notes.append(f"check 1 A/A skipped: {c1 or 'not in this eval.json'}")
        h = r["versions"].get(cfg["unchanged_rerun"])
        if h and h["verdict"] == "not compared":
            problems.append(f"{cfg['unchanged_rerun']} could not be compared: {h['reason']}")
        elif h and h["verdict"] == "regressed":
            problems.append(f"{cfg['unchanged_rerun']} was called regressed: {h['reason']}")
        elif not h:
            notes.append("unchanged rerun has no trials yet")
    else:
        notes.append("no reports/eval.json yet: only the L1 self-test ran")
    for n in notes:
        print("note:", n)
    for p in problems:
        print("FAIL:", p)
    print("gate:", "FAIL" if problems else "pass")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
