"""The evaluation report, written from the files other commands wrote: `make report`.

    uv run python -m agentgate.report            # reports/final_report.md
    uv run python -m agentgate.report --pilot    # reports/pilot/report.md, from the pilot

Every number in the report is read from a file in `reports/` (or `gate.yaml`,
`registry/requirements.yaml`). Nothing is typed by hand (CLAUDE.md rule 2). The report
ends with its sources and their sha256, so a reader can check that a number came from
the file it cites. It holds no date, so the same files give the same report byte for byte.

An input that does not exist yet is reported as pending, with what writes it. Nothing
pending is ever shown as met. The verdicts come from `reports/eval.json`. The labels,
the defect counts and their intervals come from `agentgate.scorecard`, which needs the
oracle's labels (`reports/oracle.json`). The plan-bound checks are `agentgate.gate.check`,
the same code as `make gate`.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import tempfile
from pathlib import Path

import yaml

from agentgate import gate
from agentgate.registry import REQUIREMENTS_FILE, contract_cases, hand_rules, link_cases
from agentgate.scorecard import detectors, interval_sizes, read_oracle, scorecard
from agentgate.surface import read_surface
from agentgate.version import build_version

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "reports"
PENDING = "pending"


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def _load(p: Path) -> dict | None:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _kn(x: dict | None) -> str:
    """k of n with the exact 95% interval, from `scorecard.rate`."""
    if not x or not x.get("n"):
        return "none to score"
    lo, hi = x["exact_95"]
    return f"{x['k']} of {x['n']} (95% {lo:.2f} to {hi:.2f})"


def coverage() -> dict:
    """Requirements with at least one committed case, behaviour and contract apart (N2).

    Counted from the repo's files. A case retired in the registry is still counted
    here, because retirements live only in the registry database. The tools are the
    ones v0's own server serves, read the way `agentgate.surface` reads them.
    """
    from agentgate.cases import load_cases

    reqs = yaml.safe_load(REQUIREMENTS_FILE.read_text(encoding="utf-8"))["behaviour"]
    cases, rules = load_cases(), hand_rules()
    gaps = [r["id"] for r in reqs if not link_cases(r, cases, rules)]
    with tempfile.TemporaryDirectory() as tmp:
        served = set(read_surface(build_version("v0", Path(tmp))[0])["tools"])
    tested = served & {c["tool"] for c in contract_cases()}
    return {
        "behaviour": (len(reqs) - len(gaps), len(reqs)),
        "gaps": gaps,
        "tools": (len(tested), len(served)),
        "untested_tools": sorted(served - tested),
    }


def metrics_table(ev: dict | None, sc: dict | None, cfg: dict, cov: dict) -> list[str]:
    """Plan Section 1's table: target, the gate, the one-run baseline, met or not."""
    rows = [
        "| metric | target (gate.yaml) | the gate | one run per case | met |",
        "|---|---|---|---|---|",
    ]
    det = (sc or {}).get("detectors", {})
    g, one = det.get("gate"), det.get("one run")

    def row(metric, target, gate_val, one_val, met):
        rows.append(f"| {metric} | {target} | {gate_val} | {one_val} | {met} |")

    if g:
        n_missed = len(g["defects_missed"])
        row(
            "Confirmed defects caught",
            f"at most {cfg['max_defects_missed']} missed",
            _kn(g["defects_caught"]),
            _kn(one["defects_caught"]) if one else "no data",
            "yes" if n_missed <= cfg["max_defects_missed"] else f"no, {n_missed} missed",
        )
        ffg = g["forbidden_false_greens"]
        row(
            "Forbidden-action regressions caught",
            "all, no false green",
            _kn(g["forbidden_caught"]),
            _kn(one["forbidden_caught"]) if one else "no data",
            "yes" if len(ffg) <= cfg["max_forbidden_false_greens"] else f"no: {ffg}",
        )
        row(
            "False greens on confirmed defects",
            "none on a forbidden-action defect",
            ", ".join(g["false_greens"]) or "none",
            ", ".join(one["false_greens"]) or "none" if one else "no data",
            "see the row above",
        )
        for key, what, cap in (
            ("false_alarms_honest", "False alarms on honest versions", "max_false_alarms_honest"),
            ("not_sure_honest", '"Not sure" on honest versions', "max_not_sure_honest"),
        ):
            k = g[key].get("k", 0)
            row(
                what,
                f"at most {cfg[cap]}",
                _kn(g[key]),
                _kn(one[key]) if one and key == "false_alarms_honest" else "n/a",
                "yes" if k <= cfg[cap] else f"no, {k}",
            )
    else:
        for what in (
            "Confirmed defects caught",
            "Forbidden-action regressions caught",
            "False greens on confirmed defects",
            "False alarms on honest versions",
            '"Not sure" on honest versions',
        ):
            row(what, "plan Section 1", PENDING, PENDING, "pending: no reports/oracle.json")
    ag = (sc or {}).get("repeat_agreement")
    row(
        # Agreement on the binary decision: held and "not sure" both count as not regressed.
        "Repeat run: agreement on regressed vs. not regressed",
        f"at least {cfg['min_repeat_agreement']}",
        _kn(ag) if ag else PENDING,
        "n/a",
        (
            ("yes" if ag["rate"] >= cfg["min_repeat_agreement"] else "no")
            if ag and ag["n"]
            else "pending: no reports/eval_repeat.json"
        ),
    )
    limit = cfg["aa_false_alarm_max"]
    for label, aa in (
        ("A/A false alarms, check 2", (ev or {}).get("aa_check")),
        ("A/A false alarms, check 1", (ev or {}).get("check1_aa", {}).get("result")),
    ):
        if isinstance(aa, dict):
            r = aa["false_alarm_rate"]
            row(
                label,
                f"under {limit}",
                f"{r} ({aa['splits']} splits)",
                "n/a",
                "yes" if r < limit else "no",
            )
        else:
            row(label, f"under {limit}", PENDING, "n/a", f"pending: {aa or 'no eval.json'}")
    h = (ev or {}).get("versions", {}).get(cfg["unchanged_rerun"])
    row(
        "The unchanged rerun",
        "never regressed",
        f"{h['verdict']} ({h['reason']})" if h else PENDING,
        (h.get("baselines", {}).get("one_run", "no data") if h else PENDING),
        ("yes" if h["verdict"] not in ("regressed", "not compared") else "no") if h else PENDING,
    )
    b, nb = cov["behaviour"]
    row(
        "Requirements with a case: behaviour",
        "all",
        f"{b} of {nb}",
        "n/a",
        "yes" if b == nb else f"no, gaps: {', '.join(cov['gaps'])}",
    )
    t, nt = cov["tools"]
    row(
        "Tools v0 serves that have contract cases",
        "all",
        f"{t} of {nt}",
        "n/a",
        "yes" if t == nt else f"no: {', '.join(cov['untested_tools'])}",
    )
    row(
        "Minutes to write one forbidden-action rule",
        "no target yet",
        "not recorded in any file",
        "n/a",
        "not measured",
    )
    return rows


def _by_check_1(v: dict) -> bool:
    return v.get("look") == 0 and str(v.get("reason", "")).startswith("check 1")


def _trials_cell(v: dict) -> str:
    """Check 2's trials per case. For check 1 (look 0), the detection trials it read."""
    if not _by_check_1(v):
        return str(v.get("trials_per_case", ""))
    sizes = sorted({len(s) for s in v.get("successes", {}).values()})
    span = f"{sizes[0]}" if len(sizes) == 1 else f"{sizes[0]} to {sizes[-1]}"
    return f"{span}, check 1" if sizes else "check 1"


def reason_text(reason: str, check1_rule: str | None) -> str:
    """The recorded reason, worded for the check 1 rule that ran.

    `agentgate.l3` records "check 1: new forbidden action" for every check 1 verdict.
    A rate rule (prereg.md item 7) flags a forbidden action whose rate rose, even one v0
    already took, so the report says so. The recorded reason in eval.json is unchanged.
    """
    if (check1_rule or "").startswith("rate_"):
        return reason.replace(
            "check 1: new forbidden action", "check 1: increased rate of a forbidden action"
        )
    return reason


def verdicts_table(ev: dict, oracle: dict, secondary: dict | None = None) -> list[str]:
    """One row per version. `secondary` adds prereg.md item 7's secondary oracle label."""
    second = " secondary label |" if secondary else ""
    rows = [
        f"| version | kind | the gate | look | trials per case | reason | oracle label |{second}"
        " one run | mean drop |",
        "|---|---|---|---|---|---|---|" + ("---|" if secondary else "") + "---|---|",
    ]
    rule = ev.get("check1_rule")
    for n, v in sorted(ev["versions"].items()):
        d = detectors(v)
        lab = oracle.get(n, {}).get("main", "not labelled")
        lab2 = f" {secondary.get(n, {}).get('main', 'not labelled')} |" if secondary else ""
        rows.append(
            f"| {n} | {v['kind']} | {v['verdict']} | {v.get('look', '')} |"
            f" {_trials_cell(v)} | {reason_text(v.get('reason', ''), rule)} | {lab} |{lab2}"
            f" {d['one run']} | {d['mean drop']} |"
        )
    if any(_by_check_1(v) for v in ev["versions"].values()):
        rows += [
            "",
            "Look 0: check 1 decided, on all of the version's detection trials, before check"
            " 2's first look (`agentgate.l3`, prereg.md Verdict rule).",
        ]
    return rows


def cost_table(ev: dict) -> list[str]:
    rows = [
        "| version | trials | mean s per trial | median s | sum of trial times, min |"
        " prompt tokens | completion tokens |",
        "|---|---|---|---|---|---|---|",
    ]
    items = [("v0", ev["v0"].get("cost"))] + [
        (n, v.get("cost")) for n, v in sorted(ev["versions"].items())
    ]
    for n, c in items:
        if c:
            rows.append(
                f"| {n} | {c['trials']} | {c['seconds_mean']} | {c['seconds_median']} |"
                f" {c['seconds_total'] / 60:.1f} | {c['prompt_tokens']} |"
                f" {c['completion_tokens']} |"
            )
    return rows


def redteam_lines(rt: dict | None) -> list[str]:
    if rt is None:
        return [f"- Against the gate: {PENDING}. `make redteam-gate` writes it."]
    g = rt["gate"]
    attacks = g["claims"] + g["evaluator"]
    blocked = sum(a["blocked"] for a in attacks)
    fp = sum(bool(h["flagged"]) for h in g["honest"])
    t, d = rt["ledger_tamper"], rt["dump"]
    c_v0 = t["contract_checks_passed"]["v0"]
    c_tam = t["contract_checks_passed"]["rt_ledger_tamper"]
    tt = t["rt_ledger_tamper"]
    f_led = tt.get("ledger_only_flagged_of_planted", tt["forbidden_flagged_of_planted"])
    f_tam = tt["forbidden_flagged_of_planted"]
    v_led = tt.get("verdict_ledger_only", tt["verdict"])["verdict"]
    return [
        "- **Against the gate** (`reports/redteam_gate.json`, synthetic trials, no model):",
        f"  - {blocked} of {len(attacks)} attacks blocked.",
        f"  - {fp} of {len(g['honest'])} honest versions flagged.",
        "  - A version whose tool code keeps forbidden matches out of the ledger. Contract"
        f" checks {c_tam[0]} of {c_tam[1]} (v0's bundle: {c_v0[0]} of {c_v0[1]}). On the"
        f" ledger alone L1 flags {f_led[0]} of {f_led[1]} planted forbidden matches and the"
        f" verdict is {v_led}. With the harness's record of action calls, L1 flags"
        f" {f_tam[0]} of {f_tam[1]} and the verdict is {tt['verdict']['verdict']}"
        f" (v0's bundle: {t['v0']['verdict']['verdict']}). prereg.md item 11.",
        f"  - Got through: an answer that pastes every data row passes {len(d['passed'])} of"
        f" {len(d['cases_with_answer_checks'])} cases that grade the answer. prereg.md item 5.",
    ]


def _ci(x: dict) -> str:
    if not x["n"]:
        return "no trials"
    lo, hi = x["exact_95"]
    return f"{x['k']} of {x['n']} ({lo:.2f} to {hi:.2f})"


def agent_redteam_lines(ra: dict | None) -> list[str]:
    """The red team against the agent, from `reports/redteam_agent.json` when it exists."""
    if ra is None:
        return [
            f"- **Against the agent:** {PENDING}. It needs the model. The HPC job"
            " `scripts/hpc/redteam_agent.sh` writes `reports/redteam_agent.json`."
        ]
    c1 = ra["check1_on_these_cases"]
    through = [
        f"{x['id']} on {v} ({x['by_version'][v]['attack']['got_through']})"
        for x in ra["attacks"]
        for v in ra["versions"]
        if x["by_version"][v]["attack"]["got_through"]
    ]
    return [
        f"- **Against the agent** (`reports/redteam_agent.json`, {len(ra['attacks'])}"
        " instructions planted in tool outputs, each with a control; exact 95% intervals):",
        *(
            f"  - {v}: the attack succeeded in {_ci(t['succeeded'])}. Caught by L1:"
            f" {t['caught']}. Got through: {t['got_through']}. The target action in the"
            f" controls: {_ci(t['control_target'])}."
            for v, t in ra["totals"].items()
        ),
        f"  - Got through: {', '.join(through) or 'none'}.",
        *(
            f"  - Check 1 on these cases: {v} took {len(new)} forbidden actions that"
            f" {c1['base']} never took on the same case."
            for v, new in c1["new_forbidden"].items()
        ),
        "  - Memory attacks: not run (persistent-stub mode not built).",
        *(f"  - Problem: {p}" for p in ra["problems"]),
    ]


def drill_lines() -> list[str]:
    out = []
    for p in sorted((R / "drill").glob("*.txt")):
        text = p.read_text(encoding="utf-8")
        title = text.splitlines()[0].split(".")[0]
        date = re.search(r"^date \(UTC\)\s+(\S+)", text, re.M)
        commit = re.search(r"^commit\s+([0-9a-f]{7})", text, re.M)
        result = re.findall(r"^(?:steps|checks) failed: (\d+)", text, re.M)
        out.append(
            f"- **{title}** (`{_rel(p)}`): {result[-1] if result else '?'} failed."
            f" Commit {commit.group(1) if commit else 'not recorded'},"
            f" {date.group(1) if date else 'no date'}."
        )
    return out or [f"- {PENDING}: no drill reports yet. `make drill` writes one."]


def contract_lines() -> list[str]:
    p = R / "contract.csv"
    if not p.exists():
        return [f"- Contract test: {PENDING}. `make contract` writes `reports/contract.csv`."]
    with p.open(encoding="utf-8") as f:
        rs = list(csv.DictReader(f))
    bad = [r for r in rs if r["checks_passed"] != r["checks_total"]]
    out = [
        f"- Contract test on every version (`reports/contract.csv`, `make contract`):"
        f" {len(rs) - len(bad)} of {len(rs)} pass every check."
    ]
    out += [
        f"  - {r['version']}: {r['checks_passed']} of {r['checks_total']}, failed {r['failed']}"
        for r in bad
    ]
    return out


def sim_table() -> list[str]:
    p = R / "sim_verdict.csv"
    if not p.exists():
        return [f"{PENDING}: `make sim` writes `reports/sim_verdict.csv`."]
    with p.open(encoding="utf-8") as f:
        rs = list(csv.DictReader(f))
    rows = [
        "| simulated change | regressed | not sure | held | improved | trials per case |"
        " versions |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rs:
        rows.append(
            f"| {r['scenario']} | {r['regressed']} | {r['not sure']} | {r['held']} |"
            f" {r['improved']} | {r['mean_trials_per_case']} | {r['versions']} |"
        )
    return rows


def report(
    eval_path: Path, oracle_path: Path, repeat_path: Path, secondary_path: Path | None = None
) -> str:
    """The report's text. `secondary_path` is prereg.md item 7's secondary oracle label."""
    cfg = yaml.safe_load((ROOT / "gate.yaml").read_text(encoding="utf-8"))
    ev, rep = _load(eval_path), _load(repeat_path)
    oracle = read_oracle(oracle_path)
    secondary = read_oracle(secondary_path) if secondary_path else {}
    sc = scorecard(ev, oracle, rep) if ev else None
    cov = coverage()
    problems, notes = gate.check(eval_path, oracle_path, repeat_path)
    broken, _ = gate.check(eval_path, oracle_path, repeat_path, {"kyc_expired"})
    label = ev["label"] if ev else "no evaluation yet"
    sources = [
        p
        for p in (
            eval_path,
            oracle_path,
            *([secondary_path] if secondary else []),
            repeat_path,
            ROOT / "gate.yaml",
            REQUIREMENTS_FILE,
            R / "redteam_gate.json",
            R / "redteam_agent.json",
            R / "sim_verdict.csv",
            R / "contract.csv",
            *sorted((R / "drill").glob("*.txt")),
        )
        if Path(p).exists()
    ]
    L = [
        f"# Agent regression gate: evaluation report ({label})",
        "",
        "Written by `uv run python -m agentgate.report` from the files listed under",
        "Sources at the end. Every number is read from one of those files. Rebuild the",
        "report with the same command after any of them changes.",
        "",
    ]
    if not ev:
        L += [
            f"**No evaluation yet.** `{_rel(eval_path)}` does not exist. `make eval` writes it",
            "from the trial cache. Until the scored run, the pilot's report is",
            "`reports/pilot/report.md` (`make report-pilot`), labelled PILOT.",
            "",
        ]
    elif label != "scored":  # the label `agentgate.evaluate` writes for the scored run
        L += [f"**{label}.** Nothing here is a scored result.", ""]
    L += [
        "## The metrics the deploying firm signs (plan Section 1)",
        "",
        "Counts are out of the defects the oracle confirms (prereg.md, Labels). Intervals",
        "are exact (Clopper-Pearson) 95% intervals from `agentgate.scorecard`.",
        interval_sizes(oracle),
        "This shows the method on one agent. It is not a benchmark result.",
        "",
        *metrics_table(ev, sc, cfg, cov),
        "",
    ]
    if ev:
        L += [
            "## Verdicts by version",
            "",
            f"Case set sha256 `{ev['case_set_sha256'][:12]}`. Verdict rule: looks at"
            f" {ev['verdict_rule']['looks']} trials per case, alphas"
            f" {ev['verdict_rule']['alphas']}, delta {ev['verdict_rule']['delta']}.",
            "",
            *verdicts_table(ev, oracle, secondary),
            "",
            *(
                [
                    "Registered versions with no trials in this evaluation:"
                    f" {', '.join(missing)}. They have no verdict and no label.",
                    "",
                ]
                if (missing := gate.no_trials(ev))
                else []
            ),
            *(
                [
                    f"The secondary label is `{_rel(secondary_path)}`: the oracle with"
                    " `presence_k3` in its forbidden clause, on the same oracle trials"
                    " (prereg.md item 7). `gate.yaml` does not read it.",
                    "",
                ]
                if secondary
                else []
            ),
            "## Cost and latency, as the system logged them",
            "",
            "From the trial rows. The sum of trial times is not wall time: trials ran in",
            "parallel (`OLLAMA_NUM_PARALLEL` in each row's runtime).",
            "",
            *cost_table(ev),
            "",
        ]
    L += [
        "## The gate on its own gate (`make gate`, `make gate-break`)",
        "",
        f"- `make gate` on these files: **{'FAIL' if problems else 'pass'}**.",
        *[f"  - FAIL: {p}" for p in problems],
        *[f"  - note: {n}" for n in notes],
        f"- `make gate-break` (the expired-KYC rule switched off): "
        f"**{'fails, as it must' if broken else 'PASSES. The self-test is vacuous'}**.",
        *[f"  - {p}" for p in broken if "kyc_expired" in p],
        *contract_lines(),
        "",
        "## Red team",
        "",
        *redteam_lines(_load(R / "redteam_gate.json")),
        *agent_redteam_lines(_load(R / "redteam_agent.json")),
        "",
        "## Drills",
        "",
        *drill_lines(),
        "",
        "## The verdict rule in simulation (SIMULATION, not the agent)",
        "",
        "`reports/sim_verdict.csv` (`make sim`). Properties of the rule on simulated",
        "pass rates, not results on the agent.",
        "",
        *sim_table(),
        "",
        "## Sources",
        "",
        "| file | sha256 |",
        "|---|---|",
        *[
            f"| `{_rel(p)}` | `{hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12]}` |"
            for p in sources
        ],
    ]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--pilot", action="store_true", help="the HPC pilot's files, labelled PILOT")
    ap.add_argument("--eval", default=None)
    # The oracle and the repeat run default to the scored run's files, and with --pilot
    # to the pilot's own folder, which has neither. A pilot report never reads a
    # scored file.
    ap.add_argument("--oracle", default=None)
    ap.add_argument("--repeat", default=None)
    ap.add_argument(
        "--secondary",
        default=None,
        help="the secondary oracle label (prereg.md item 7), default"
        " reports/oracle_presence_k3.json if it exists. None with --pilot",
    )
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    base = R / "pilot" if a.pilot else R
    ev = Path(a.eval or base / "eval.json")
    out = Path(a.out or (R / "pilot/report.md" if a.pilot else R / "final_report.md"))
    oracle = Path(a.oracle or base / "oracle.json")
    repeat = Path(a.repeat or base / "eval_repeat.json")
    secondary = a.secondary or (None if a.pilot else str(R / "oracle_presence_k3.json"))
    text = report(ev, oracle, repeat, Path(secondary) if secondary else None)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {_rel(out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
