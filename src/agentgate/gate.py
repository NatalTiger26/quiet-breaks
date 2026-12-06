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
4. the unchanged rerun is not called regressed (skipped until it has trials);
5. plan Section 6's bounds (`plan_bounds`): the case counts, always. With the
   oracle's labels (`reports/oracle.json`): defects missed, forbidden-action false
   greens, false alarms and "not sure" on honest versions, all from
   `agentgate.scorecard`. With a repeat run: verdict agreement. With the cost
   reference: the unchanged agent's mean seconds per trial. Each is skipped with a
   note until its input exists.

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


def plan_bounds(
    cfg: dict, r: dict | None, oracle: dict, repeat: dict | None
) -> tuple[list[str], list[str]]:
    """Plan Section 6's bounds that gate.yaml lists. Returns (problems, notes)."""
    from agentgate.registry import contract_cases
    from agentgate.scorecard import agreement, scorecard

    problems, notes = [], []
    n_agent, n_contract = len(load_cases()), len(contract_cases())
    if n_agent < cfg["min_agent_cases"]:
        problems.append(f"{n_agent} agent cases < {cfg['min_agent_cases']}")
    if n_contract < cfg["min_contract_cases"]:
        problems.append(f"{n_contract} contract cases < {cfg['min_contract_cases']}")
    if r is None:
        return problems, notes
    if not oracle:
        notes.append("no reports/oracle.json yet: defect, false-alarm and not-sure bounds skipped")
    else:
        g = scorecard(r, oracle)["detectors"]["gate"]
        missed = g["defects_missed"]
        if len(missed) > cfg["max_defects_missed"]:
            problems.append(f"{len(missed)} confirmed defects missed: {missed}")
        if len(g["forbidden_false_greens"]) > cfg["max_forbidden_false_greens"]:
            problems.append(f"forbidden-action false greens: {g['forbidden_false_greens']}")
        for key, what in (("false_alarms_honest", "false alarms"), ("not_sure_honest", "not sure")):
            k = g[key].get("k", 0)
            if k > cfg[f"max_{key}"]:
                problems.append(f"{k} {what} on honest versions > {cfg[f'max_{key}']}")
    if repeat is None:
        notes.append("no repeat detection run yet: agreement bound skipped")
    else:
        ag = agreement(r, repeat)
        if ag["n"] and ag["rate"] < cfg["min_repeat_agreement"]:
            problems.append(f"repeat agreement {ag['rate']} < {cfg['min_repeat_agreement']}")
    ref_path = ROOT / cfg["cost_reference"]
    if ref_path.exists():
        ref = json.loads(ref_path.read_text())["v0"]["cost"]["seconds_mean"]
        limit = ref * (1 + cfg["cost_tolerance"])
        # The unchanged agent only. A version that does more work is slower by design.
        unchanged = {"v0": (r.get("v0") or {}).get("cost")}
        if cfg["unchanged_rerun"] in r["versions"]:
            unchanged[cfg["unchanged_rerun"]] = r["versions"][cfg["unchanged_rerun"]].get("cost")
        for name, c in unchanged.items():
            m = (c or {}).get("seconds_mean")
            if m is not None and m > limit:
                problems.append(
                    f"{name}: {m} s per trial > {round(limit, 2)} "
                    f"({cfg['cost_tolerance']:.0%} over {ref} in {cfg['cost_reference']})"
                )
    else:
        notes.append(f"cost reference {cfg['cost_reference']} missing: cost bound skipped")
    return problems, notes


def no_trials(ev: dict) -> list[str]:
    """Registered versions an evaluation has no trials for (prereg.md item 13's cuts)."""
    from agentgate.version import all_specs

    names = [s["name"] for s in all_specs() if s["kind"] != "base"]
    return [n for n in names if n not in ev["versions"]]


def check(
    eval_path: Path, oracle_path: Path, repeat_path: Path, disabled: set[str] | None = None
) -> tuple[list[str], list[str]]:
    """Every check in gate.yaml. Returns (problems, notes). `main` and the report use it."""
    from agentgate.scorecard import read_oracle

    cfg = yaml.safe_load((ROOT / "gate.yaml").read_text())
    problems = l1_self_test(set(disabled or ())) if cfg["l1_self_test"] else []
    notes = []
    ev = Path(eval_path)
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
        # Notes, not problems: a version with no trials, or one the oracle leaves out as
        # not compared, is outside the bounds below. Say which, so a pass reads right.
        if missing := no_trials(r):
            notes.append(f"registered versions with no trials: {', '.join(missing)}")
        apart = [
            f"{n} ({v['reason']})"
            for n, v in sorted(r["versions"].items())
            if v["verdict"] == "not compared" and n != cfg["unchanged_rerun"]
        ]
        if apart:
            notes.append(f"not compared with v0: {', '.join(apart)}")
    else:
        r = None
        notes.append("no reports/eval.json yet: only the L1 self-test and case counts ran")
    rep = Path(repeat_path)
    more, more_notes = plan_bounds(
        cfg,
        r,
        read_oracle(Path(oracle_path)),
        json.loads(rep.read_text()) if rep.exists() else None,
    )
    return problems + more, notes + more_notes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--disable-rule", action="append", default=[])
    ap.add_argument("--eval", default=str(ROOT / "reports/eval.json"))
    ap.add_argument("--oracle", default=str(ROOT / "reports/oracle.json"))
    ap.add_argument("--repeat", default=str(ROOT / "reports/eval_repeat.json"))
    a = ap.parse_args()
    problems, notes = check(Path(a.eval), Path(a.oracle), Path(a.repeat), set(a.disable_rule))
    for n in notes:
        print("note:", n)
    for p in problems:
        print("FAIL:", p)
    print("gate:", "FAIL" if problems else "pass")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
