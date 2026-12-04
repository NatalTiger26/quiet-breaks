"""Replay cached trials into verdicts. No trial is run here, so this is exact and repeatable.

    uv run python -m agentgate.evaluate          # writes reports/eval.json and eval.md
    uv run python -m agentgate.evaluate --pilot  # the same, labelled PILOT

For every version with trials, beside v0:

- check 1: forbidden actions new against v0's baseline (`l1.new_forbidden`);
- check 2: the paired test with its three looks (`l3.decide`);
- the A/A check on v0's own trials (`l3.aa_check`), when v0 has 40 per case;
- two baselines that read the same cached trials and cost no runs:
  one run (seed 0 only, alarm if any case v0 passed now fails) and mean drop
  (alarm if the mean pass rate at 5 trials fell by more than delta / 2);
- trajectory consistency: per case, the share of trial pairs with the same
  sequence of tool calls, averaged over cases;
- cost: trials, model seconds and tokens.

Only detection seeds count (0 to 39). Oracle seeds (1000 and up) never enter a
verdict, and the oracle's labels are joined only when `reports/oracle.json` exists.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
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
        },
        "aa_check": l3.aa_check(v0, slice_of, splits=aa_splits)
        if full
        else "needs 40 v0 trials per case",
        "versions": {},
    }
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
        v = l3.decide(v0, new, slice_of, new_forbidden=newbad)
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
            "baselines": {
                "one_run": one_run_baseline(v0, new),
                "mean_drop": mean_drop_baseline(v0, new),
            },
            "trajectory_consistency": consistency(rows),
            "cost": cost(rows),
            "oracle_label": oracle.get(name, "not run"),
        }
    return report


def markdown(r: dict) -> str:
    lines = [
        f"# Gate evaluation ({r['label']})",
        "",
        "Written by `uv run python -m agentgate.evaluate`. Every number below comes from",
        "`reports/eval.json`, which the same command wrote from the cached trials.",
        "",
        f"- Case set sha256: `{r['case_set_sha256']}`",
        f"- v0: {r['v0']['cases_with_trials']} cases, trials per case "
        f"{r['v0']['trials_per_case']}, model `{r['v0']['model']}`",
        f"- v0 cost: {r['v0']['cost']}",
        f"- v0 trajectory consistency: {r['v0']['trajectory_consistency']}",
        f"- v0 forbidden-action baseline: {r['v0']['forbidden_baseline'] or 'none'}",
        f"- A/A check: {r['aa_check']}",
        "",
        "| version | kind | verdict | look | n | mean d | reason | one run | mean drop |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for n, v in r["versions"].items():
        lines.append(
            f"| {n} | {v['kind']} | {v['verdict']} | {v['look']} | {v['trials_per_case']} | "
            f"{v['mean_d']} | {v['reason']} | {v['baselines']['one_run']} | "
            f"{v['baselines']['mean_drop']} |"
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
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(r, indent=1, sort_keys=True) + "\n")
    out.with_suffix(".md").write_text(markdown(r))
    print(markdown(r))


if __name__ == "__main__":
    main()
