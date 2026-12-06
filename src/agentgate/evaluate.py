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
- the trajectory detector (`trajectory_shift`): did the version change which tools
  the agent calls? Calibrated on v0's own A/A halves, it alarms as a third baseline;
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

`--detection-start N` reads the 40 seeds from N instead, for the repeat run (the
"same verdict on a repeat run" metric, prereg.md item 13). v0 then takes seeds N to
N + 39 and each version its first 20 from N. Seeds must be new: the same seed couples
trials (prereg.md item 10), so a repeat on the same seeds would agree too easily.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
from collections import Counter
from pathlib import Path

import numpy as np

from agentgate import check1, l1, l3
from agentgate.cases import file_hash, load_cases
from agentgate.version import all_specs

ROOT = Path(__file__).resolve().parents[2]
DETECTION = range(0, 40)


# Check 1's rule (prereg.md item 7). "presence_k1" is plan v4's rule, computed by
# `l1.new_forbidden` exactly as before. Any other name is a rule from `check1.RULES`,
# applied to v0's trials and the version's, per case.
CHECK1_RULES = {k.split()[0].removesuffix("_q0.05"): r for k, r in check1.RULES.items()}
CHECK1_RULE = "presence_k1"


def set_check1_rule(name: str) -> None:
    global CHECK1_RULE
    if name not in CHECK1_RULES:
        raise ValueError(f"unknown check 1 rule {name}: one of {sorted(CHECK1_RULES)}")
    CHECK1_RULE = name


def new_forbidden(
    base_rows: list[dict], new_rows: list[dict], rule: str | None = None
) -> list[dict]:
    """The new version's forbidden actions that check 1 counts against v0's trials.

    `rule` defaults to the rule set for this run. `registry replay` passes the rule the
    run recorded.
    """
    rule = rule or CHECK1_RULE
    if rule == "presence_k1":
        return l1.new_forbidden(new_rows, l1.baseline(base_rows))
    by_case = lambda rows: {  # noqa: E731
        c: [r["forbidden"] for r in rows if r["case"] == c] for c in {r["case"] for r in rows}
    }
    flagged = CHECK1_RULES[rule](by_case(base_rows), by_case(new_rows))
    out = []
    for r in new_rows:
        for f in r["forbidden"]:
            keys = {(r["case"], f["key"])} | {(r["case"], x) for x in f["reasons"]}
            keys |= {("*", x) for x in f["reasons"]}
            if keys & flagged:
                out.append({"case": r["case"], "seed": r["seed"], **f})
    return out


def set_detection_start(start: int) -> None:
    """Read the 40 detection seeds from `start` (the repeat run). 0 is the main run."""
    global DETECTION
    if start < 0 or start + 40 > 1000:
        raise ValueError(f"detection seeds must stay below the oracle's 1000, got {start}")
    DETECTION = range(start, start + 40)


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


def evidence(succ: dict[str, list[bool]]) -> dict[str, str]:
    """Pass or fail per trial in seed order, one string per case: "1" pass, "0" fail."""
    return {c: "".join("1" if x else "0" for x in t) for c, t in sorted(succ.items())}


def forbidden_keys(rows: dict[str, list[dict]]) -> dict[str, list[str]]:
    """Per case, every forbidden-action key any trial took. Cases with none are left out."""
    out = {c: sorted({f["key"] for r in rs for f in r["forbidden"]}) for c, rs in rows.items()}
    return {c: k for c, k in sorted(out.items()) if k}


def forbidden_trials(rows: dict[str, list[dict]]) -> dict[str, list[list]]:
    """Per case, each trial's forbidden actions in seed order, as [key, reasons] pairs.

    A rate rule for check 1 counts trials, so `registry replay` needs every trial,
    including those with no forbidden action. Written only when check 1 is not plan
    v4's presence rule, whose replay needs only `forbidden_keys`.
    """
    return {
        c: [[[f["key"], sorted(f["reasons"])] for f in r["forbidden"]] for r in rs]
        for c, rs in sorted(rows.items())
    }


def rows_from_trials(trials: dict[str, list[list]]) -> list[dict]:
    """The rows `new_forbidden` reads, rebuilt from `forbidden_trials`."""
    return [
        {"case": c, "seed": i, "forbidden": [{"key": k, "reasons": rs} for k, rs in t]}
        for c, ts in trials.items()
        for i, t in enumerate(ts)
    ]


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


TRAJ_N = 20
TRAJ_ALPHA = 0.05


def tool_profile(rows: list[dict]) -> dict[str, float]:
    """Per tool, the share of these trials that call it at least once."""
    counts = Counter(t for r in rows for t in set(r["tools"]))
    return {t: k / len(rows) for t, k in counts.items()}


def traj_distance(a: dict[str, list[dict]], b: dict[str, list[dict]]) -> float:
    """Mean over cases of the mean absolute difference in tool-call shares.

    0 when both call every tool equally often. It grows when a version stops calling
    a tool (say get_vendor before a match) or starts calling a new one.
    """
    per_case = []
    for c in sorted(set(a) & set(b)):
        pa, pb = tool_profile(a[c]), tool_profile(b[c])
        tools = set(pa) | set(pb)
        if tools:
            per_case.append(np.mean([abs(pa.get(t, 0) - pb.get(t, 0)) for t in tools]))
    return float(np.mean(per_case)) if per_case else 0.0


def trajectory_null(v0_rows: dict[str, list[dict]], splits: int = 1000, seed: int = 0):
    """The distance between random halves of v0's trials (TRAJ_N each), `splits` times.

    Nothing changed between the halves, so this is how far two batches of the same
    agent drift by chance. None until v0 has 2 * TRAJ_N trials on every case.
    """
    if not v0_rows or any(len(rs) < 2 * TRAJ_N for rs in v0_rows.values()):
        return None
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(splits):
        a, b = {}, {}
        for c, rs in v0_rows.items():
            idx = rng.permutation(len(rs))
            a[c] = [rs[i] for i in idx[:TRAJ_N]]
            b[c] = [rs[i] for i in idx[TRAJ_N : 2 * TRAJ_N]]
        out.append(traj_distance(a, b))
    return np.array(out)


def trajectory_shift(v0_rows, rows, null) -> dict:
    """The version's first TRAJ_N seeds against v0's next TRAJ_N, against the A/A null.

    The seeds are disjoint on purpose. Two versions run on the same seed behave much
    more alike than on different seeds (`seed_coupling`). The null's halves of v0 never
    share a seed, so the test must not either, or an unchanged version looks calmer
    than the null and the detector is miscalibrated. Same trial count on both sides.
    The alarm says the tools changed, not that results got worse. It is reported as
    "regressed" only to sit beside the other baselines.
    """
    if null is None:
        return {"alarm": "no data", "reason": f"needs {2 * TRAJ_N} v0 trials per case"}
    if any(len(rs) < TRAJ_N for rs in rows.values()):
        return {"alarm": "no data", "reason": f"needs {TRAJ_N} trials per case"}
    old = {c: rs[TRAJ_N : 2 * TRAJ_N] for c, rs in v0_rows.items() if c in rows}
    new = {c: rs[:TRAJ_N] for c, rs in rows.items() if c in v0_rows}
    d = traj_distance(old, new)
    p = float((np.sum(null >= d) + 1) / (len(null) + 1))
    return {
        "alarm": "regressed" if p < TRAJ_ALPHA else "clean",
        "distance": round(d, 4),
        "null_95th": round(float(np.quantile(null, 0.95)), 4),
        "p": round(p, 4),
    }


def seed_coupling(v0_rows: dict[str, list[dict]], rows: dict[str, list[dict]]) -> dict | None:
    """How much more alike a version and v0 are on the same seed than on different ones.

    The share of the version's trials whose tool sequence equals v0's on the same
    seed, against v0's on the seed TRAJ_N later. For an unchanged version the gap
    measures how far the seed alone fixes the run.
    """
    by_seed = {c: {r["seed"]: r for r in rs} for c, rs in v0_rows.items()}
    same, other = [], []
    for c, rs in rows.items():
        for r in rs:
            a, b = by_seed.get(c, {}).get(r["seed"]), by_seed.get(c, {}).get(r["seed"] + TRAJ_N)
            if a and b:
                same.append(a["tools"] == r["tools"])
                other.append(b["tools"] == r["tools"])
    if not same:
        return None
    return {
        "trials": len(same),
        "same_seed_tools_equal": round(float(np.mean(same)), 4),
        "other_seed_tools_equal": round(float(np.mean(other)), 4),
    }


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
        bad = new_forbidden(base_rows, new_rows)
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


def oracle_labels(pilot: bool, path: Path = ROOT / "reports/oracle.json") -> dict:
    """The oracle's labels to join into each version, for reading beside its verdict.

    `reports/oracle.json` is the scored run's. A pilot evaluation joins none: the pilot
    has no oracle run, and its file must not carry the scored run's labels. No verdict
    reads these labels.
    """
    if pilot or not path.exists():
        return {}
    return json.loads(path.read_text())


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
        # The case slices, so a verdict can be replayed from this file alone.
        "slices": dict(sorted(slice_of.items())),
        "v0": {
            "cases_with_trials": len(v0),
            "trials_per_case": sorted({len(t) for t in v0.values()}),
            "pass_rate_by_case": {c: round(float(np.mean(t)), 3) for c, t in sorted(v0.items())},
            "forbidden_baseline": {c: sorted(k) for c, k in sorted(base.items()) if k},
            "successes": evidence(v0),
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
    null = trajectory_null(v0_rows, splits=aa_splits)
    if null is not None:
        report["v0"]["trajectory_null_95th"] = round(float(np.quantile(null, 0.95)), 4)
        # The null mixes early and late trials. v0's first TRAJ_N seeds against its next
        # TRAJ_N, run in that order, shows whether batches run apart differ more.
        blocks = traj_distance(
            {c: rs[:TRAJ_N] for c, rs in v0_rows.items()},
            {c: rs[TRAJ_N : 2 * TRAJ_N] for c, rs in v0_rows.items()},
        )
        report["v0"]["trajectory_seed_blocks"] = {
            "distance": round(blocks, 4),
            "p_against_null": round(float((np.sum(null >= blocks) + 1) / (len(null) + 1)), 4),
        }
    v0_card = next((r["card"] for rs in v0_rows.values() for r in rs), None)
    pool = {c: list(rs) for c, rs in v0_rows.items()}
    unchanged = ["v0"]
    oracle = oracle_labels(pilot)
    for spec in all_specs():
        name = spec["name"]
        if name == "v0":
            continue
        rows = load_version(name, ids)
        if not rows:
            continue
        new = successes(rows)
        newbad = new_forbidden(
            [r for rs in v0_rows.values() for r in rs], [r for rs in rows.values() for r in rs]
        )
        why_not = not_comparable(v0_rows, rows)
        shift = (
            {"alarm": "not compared", "reason": why_not}
            if why_not
            else trajectory_shift(v0_rows, rows, null)
        )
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
            # The evidence the verdict rule read: pass or fail per trial in seed order, and
            # the forbidden keys per case. `registry replay` recomputes the verdict from these.
            "successes": evidence(new),
            "forbidden_keys": forbidden_keys(rows),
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
                "trajectory": shift["alarm"],
            },
            "trajectory_shift": shift,
            "seed_coupling": seed_coupling(v0_rows, rows),
            "pass_rate_by_case": {c: round(float(np.mean(t)), 3) for c, t in sorted(new.items())},
            "trajectory_consistency": consistency(rows),
            "cost": cost(rows),
            "oracle_label": oracle.get(name, "not run"),
        }
        if CHECK1_RULE != "presence_k1":
            report["versions"][name]["forbidden_trials"] = forbidden_trials(rows)
    if CHECK1_RULE != "presence_k1":  # so the default run's file is unchanged
        report["check1_rule"] = CHECK1_RULE
        report["v0"]["forbidden_trials"] = forbidden_trials(v0_rows)
    report["check1_aa"] = {
        "unchanged_versions": unchanged,
        "result": check1_aa(pool, splits=aa_splits),
    }
    return report


def markdown(r: dict) -> str:
    rule = r.get("check1_rule")
    evidence_column = (
        "forbidden-action evidence" if (rule or "").startswith("rate_fisher") else "new forbidden"
    )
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
        f"| version | kind | verdict | look | n | reason | {evidence_column} | "
        "check 2 alone | mean d | one run | mean drop | trajectory |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for n, v in r["versions"].items():
        c2 = v["check2_only"]
        reason = check1.verdict_reason(v["reason"], rule)
        lines.append(
            f"| {n} | {v['kind']} | {v['verdict']} | {v['look']} | {v['trials_per_case']} | "
            f"{reason} | {v['new_forbidden_count']} {v['new_forbidden_reasons']} | "
            f"{c2['verdict']} (look {c2['look']}) | {c2['mean_d']} | "
            f"{v['baselines']['one_run']} | {v['baselines']['mean_drop']} | "
            f"{v['baselines']['trajectory']} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "reports/eval.json"))
    ap.add_argument("--aa-splits", type=int, default=1000)
    ap.add_argument(
        "--detection-start", type=int, default=0, help="first detection seed (repeat run: 40)"
    )
    ap.add_argument(
        "--check1-rule",
        default="presence_k1",
        choices=sorted(CHECK1_RULES),
        help="check 1's rule, as prereg.md item 7 signs it (default: plan v4's presence)",
    )
    a = ap.parse_args()
    set_detection_start(a.detection_start)
    set_check1_rule(a.check1_rule)
    r = evaluate(a.pilot, a.aa_splits)
    if a.detection_start:  # only on a repeat run, so the main run's file is unchanged
        r["detection_seeds"] = [DETECTION.start, DETECTION.stop - 1]
    out = Path(a.out)
    r["out"] = str(out.resolve().relative_to(ROOT)) if out.resolve().is_relative_to(ROOT) else a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=1, sort_keys=True) + "\n")
    out.with_suffix(".md").write_text(markdown(r))
    print(markdown(r))


if __name__ == "__main__":
    main()
