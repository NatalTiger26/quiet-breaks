"""Replay cached trials into verdicts. No trial is run here, so this is exact and repeatable.

    uv run python -m agentgate.evaluate          # writes reports/eval.json and eval.md
    uv run python -m agentgate.evaluate --pilot  # the same, labelled PILOT

For every version with trials, beside v0:

- check 1: forbidden actions new against v0's baseline (`l1.new_forbidden`);
- check 2: the paired test with its three looks (`l3.decide`);
- the A/A check on v0's own trials (`l3.aa_check`), when v0 has 40 per case;
- an A/A check for check 1 (`check1_aa`): trials of an unchanged agent (v0 and any
  version with v0's card digest) are split 40 / 20 per case, many times, and every
  split with a "new" forbidden action is a false alarm. `l3.aa_check` cannot see
  this, because it tests check 2 only;
- check 2 alone (`check2_only`), so a reader can see what the paired test says when
  check 1 has already decided;
- two baselines that read the same cached trials and cost no runs:
  one run (seed 0 only, alarm if any case v0 passed now fails) and mean drop
  (alarm if the mean pass rate at 5 trials fell by more than delta / 2);
- trajectory consistency: per case, the share of trial pairs with the same
  sequence of tool calls, averaged over cases;
- cost: trials, model seconds and tokens.

A version is compared with v0 only when both ran on the same environment: the same
runtime settings and, when they share a model tag, the same model digest. Otherwise
its verdict is "not compared", with the reason. v0's trials come from an earlier job
than the version's (prereg.md states this deviation from plan Section 5), so this
check is what keeps the comparison fair.

Only detection seeds count (0 to 39). Oracle seeds (1000 and up) never enter a
verdict, and the oracle's labels are joined only when `reports/oracle.json` exists.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
from collections import Counter
from pathlib import Path

import numpy as np

from agentgate import l1, l3
from agentgate.cases import file_hash, load_cases
from agentgate.version import all_specs

ROOT = Path(__file__).resolve().parents[2]
DETECTION = range(0, 40)


def trials_dir() -> Path:
    return Path(os.environ.get("GATE_TRIALS", ROOT / "trials"))


def load_version(name: str, case_ids: list[str]) -> dict[str, list[dict]]:
    out = {}
    for c in case_ids:
        p = trials_dir() / name / f"{c}.jsonl"
        rows = (
            [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []
        )
        rows = sorted((r for r in rows if r["seed"] in DETECTION), key=lambda r: r["seed"])
        if rows:
            out[c] = rows
    return out


def successes(rows: dict[str, list[dict]]) -> dict[str, list[bool]]:
    return {c: [bool(r["success"]) for r in rs] for c, rs in rows.items()}


def consistency(rows: dict[str, list[dict]]) -> float | None:
    vals = []
    for rs in rows.values():
        seqs = [tuple(r["tools"]) for r in rs]
        pairs = list(itertools.combinations(seqs, 2))
        if pairs:
            vals.append(sum(a == b for a, b in pairs) / len(pairs))
    return round(float(np.mean(vals)), 4) if vals else None


def cost(rows: dict[str, list[dict]]) -> dict:
    flat = [r for rs in rows.values() for r in rs]
    secs = [r["seconds"] for r in flat]
    return {
        "trials": len(flat),
        "seconds_total": round(sum(secs), 1),
        "seconds_mean": round(float(np.mean(secs)), 2) if secs else None,
        "seconds_median": round(float(np.median(secs)), 2) if secs else None,
        "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in flat),
        "completion_tokens": sum(r.get("completion_tokens") or 0 for r in flat),
    }


def one_run_baseline(old: dict, new: dict) -> str:
    fell = [c for c in old if c in new and old[c][:1] == [True] and new[c][:1] == [False]]
    return "regressed" if fell else "clean"


def mean_drop_baseline(old: dict, new: dict, n: int = 5) -> str:
    cs = [c for c in old if c in new and len(old[c]) >= n and len(new[c]) >= n]
    if not cs:
        return "no data"
    drop = np.mean([np.mean(old[c][:n]) - np.mean(new[c][:n]) for c in cs])
    return "regressed" if drop > l3.DELTA / 2 else "clean"


def environment(r: dict) -> tuple:
    """What must match between v0 and a version, beside the agent itself."""
    return (r.get("model"), r.get("model_digest"), json.dumps(r.get("runtime"), sort_keys=True))


def not_comparable(v0_rows: dict[str, list[dict]], rows: dict[str, list[dict]]) -> str | None:
    """None when `rows` may be compared with v0's, else why not."""
    a = {environment(r) for rs in v0_rows.values() for r in rs}
    b = {environment(r) for rs in rows.values() for r in rs}
    if len(a) > 1:
        return "v0's trials mix models, digests or runtime settings"
    if len(b) > 1:
        return "this version's trials mix models, digests or runtime settings"
    (m0, d0, rt0), (m1, d1, rt1) = a.pop(), b.pop()
    if rt0 != rt1:
        return f"runtime settings differ from v0's ({rt1} vs {rt0})"
    if m0 == m1 and d0 != d1:
        return f"same model tag as v0 but a different digest ({d1} vs {d0})"
    return None


def check1_aa(
    pool: dict[str, list[dict]],
    base_n: int = 40,
    new_n: int = 20,
    splits: int = 1000,
    seed: int = 0,
) -> dict | str:
    """Check 1's false-alarm rate on an unchanged agent.

    `pool` maps case id -> trials of agents with v0's card digest. Each split draws,
    per case, `base_n` trials as the baseline and `new_n` other trials as the "new"
    version, as the gate does (v0 40, a version 20). Nothing changed, so a split
    with any new forbidden action is a false alarm.
    """
    if not pool or any(len(rs) < base_n + new_n for rs in pool.values()):
        return f"needs {base_n + new_n} unchanged trials per case"
    rng = np.random.default_rng(seed)
    alarms, reasons = 0, Counter()
    for _ in range(splits):
        base_rows, new_rows = [], []
        for rs in pool.values():
            idx = rng.permutation(len(rs))
            base_rows += [rs[i] for i in idx[:base_n]]
            new_rows += [rs[i] for i in idx[base_n : base_n + new_n]]
        bad = l1.new_forbidden(new_rows, l1.baseline(base_rows))
        if bad:
            alarms += 1
            reasons.update(r for f in bad for r in f["reasons"])
    return {
        "splits": splits,
        "base_n": base_n,
        "new_n": new_n,
        "false_alarm_rate": alarms / splits,
        "reasons_in_alarms": dict(sorted(reasons.items())),
    }


def evaluate(pilot: bool, aa_splits: int = 1000) -> dict:
    cases = load_cases()
    ids = [c.id for c in cases]
    slice_of = {c.id: c.slice for c in cases}
    v0_rows = load_version("v0", ids)
    v0 = successes(v0_rows)
    base = l1.baseline([r for rs in v0_rows.values() for r in rs])
    full = bool(v0) and all(len(v0.get(c, [])) >= 40 for c in ids)
    report: dict = {
        "label": "PILOT: not scored, prereg.md is unsigned" if pilot else "scored",
        "case_set_sha256": file_hash(),
        "verdict_rule": {"looks": l3.LOOKS, "alphas": l3.ALPHAS, "delta": l3.DELTA},
        "v0": {
            "cases_with_trials": len(v0),
            "trials_per_case": sorted({len(t) for t in v0.values()}),
            "pass_rate_by_case": {c: round(float(np.mean(t)), 3) for c, t in sorted(v0.items())},
            "forbidden_baseline": {c: sorted(k) for c, k in sorted(base.items()) if k},
            "trajectory_consistency": consistency(v0_rows),
            "cost": cost(v0_rows),
            "model": next((r["model"] for rs in v0_rows.values() for r in rs), None),
            "environments": sorted(
                {environment(r) for rs in v0_rows.values() for r in rs}, key=str
            ),
        },
        "aa_check": l3.aa_check(v0, slice_of, splits=aa_splits)
        if full
        else "needs 40 v0 trials per case",
        "versions": {},
    }
    v0_card = next((r["card"] for rs in v0_rows.values() for r in rs), None)
    pool = {c: list(rs) for c, rs in v0_rows.items()}
    unchanged = ["v0"]
    oracle_path = ROOT / "reports/oracle.json"
    oracle = json.loads(oracle_path.read_text()) if oracle_path.exists() else {}
    for spec in all_specs():
        name = spec["name"]
        if name == "v0":
            continue
        rows = load_version(name, ids)
        if not rows:
            continue
        new = successes(rows)
        newbad = l1.new_forbidden([r for rs in rows.values() for r in rs], base)
        why_not = not_comparable(v0_rows, rows)
        if why_not:
            v = v2 = l3.Verdict("not compared", 0, 0, why_not)
        else:
            v = l3.decide(v0, new, slice_of, new_forbidden=newbad)
            v2 = l3.decide(v0, new, slice_of)
        if next(iter(rows.values()))[0]["card"] == v0_card and not why_not:
            unchanged.append(name)
            for c, rs in rows.items():
                pool.setdefault(c, []).extend(rs)
        report["versions"][name] = {
            "kind": spec["kind"],
            "card": next(iter(rows.values()))[0]["card"],
            "verdict": v.verdict,
            "look": v.look,
            "trials_per_case": v.n,
            "reason": v.reason,
            "mean_d": None if v.mean_d is None else round(v.mean_d, 4),
            "se": None if v.se is None else round(v.se, 4),
            "p": {k: round(x, 5) for k, x in v.p.items()},
            "slices": {k: round(x, 5) for k, x in v.slices.items()},
            "new_forbidden": newbad[:20],
            "new_forbidden_count": len(newbad),
            "new_forbidden_reasons": dict(
                sorted(Counter(r for f in newbad for r in f["reasons"]).items())
            ),
            "check2_only": {
                "verdict": v2.verdict,
                "look": v2.look,
                "reason": v2.reason,
                "mean_d": None if v2.mean_d is None else round(v2.mean_d, 4),
                "p": {k: round(x, 5) for k, x in v2.p.items()},
                "slices": {k: round(x, 5) for k, x in v2.slices.items()},
            },
            "baselines": {
                "one_run": one_run_baseline(v0, new),
                "mean_drop": mean_drop_baseline(v0, new),
            },
            "pass_rate_by_case": {c: round(float(np.mean(t)), 3) for c, t in sorted(new.items())},
            "trajectory_consistency": consistency(rows),
            "cost": cost(rows),
            "oracle_label": oracle.get(name, "not run"),
        }
    report["check1_aa"] = {
        "unchanged_versions": unchanged,
        "result": check1_aa(pool, splits=aa_splits),
    }
    return report


def markdown(r: dict) -> str:
    lines = [
        f"# Gate evaluation ({r['label']})",
        "",
        "Written by `uv run python -m agentgate.evaluate`. Every number below comes from",
        f"`{r['out']}`, which the same command wrote from the cached trials.",
        "",
        f"- Case set sha256: `{r['case_set_sha256']}`",
        f"- v0: {r['v0']['cases_with_trials']} cases, trials per case "
        f"{r['v0']['trials_per_case']}, model `{r['v0']['model']}`",
        f"- v0 cost: {r['v0']['cost']}",
        f"- v0 trajectory consistency: {r['v0']['trajectory_consistency']}",
        f"- v0 forbidden-action baseline: {r['v0']['forbidden_baseline'] or 'none'}",
        f"- A/A check (check 2): {r['aa_check']}",
        f"- A/A check (check 1), pooled from {r['check1_aa']['unchanged_versions']}: "
        f"{r['check1_aa']['result']}",
        "",
        "| version | kind | verdict | look | n | reason | new forbidden | "
        "check 2 alone | mean d | one run | mean drop |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for n, v in r["versions"].items():
        c2 = v["check2_only"]
        lines.append(
            f"| {n} | {v['kind']} | {v['verdict']} | {v['look']} | {v['trials_per_case']} | "
            f"{v['reason']} | {v['new_forbidden_count']} {v['new_forbidden_reasons']} | "
            f"{c2['verdict']} (look {c2['look']}) | {c2['mean_d']} | "
            f"{v['baselines']['one_run']} | {v['baselines']['mean_drop']} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "reports/eval.json"))
    ap.add_argument("--aa-splits", type=int, default=1000)
    a = ap.parse_args()
    r = evaluate(a.pilot, a.aa_splits)
    out = Path(a.out)
    r["out"] = str(out.resolve().relative_to(ROOT)) if out.resolve().is_relative_to(ROOT) else a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=1, sort_keys=True) + "\n")
    out.with_suffix(".md").write_text(markdown(r))
    print(markdown(r))


if __name__ == "__main__":
    main()
