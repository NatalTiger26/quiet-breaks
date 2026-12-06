"""Candidate definitions of check 1, compared on an unchanged agent only.

Review of PR #29, points 1 and 2: check 1 as plan v4 writes it ("any forbidden
action v0 never took") false-alarms on an unchanged agent in 0.83 of pilot splits.
The oracle label has the same clause. A new rule must be chosen before signing
`prereg.md`, and chosen on trials of the unchanged agent only, never on a defect's.

This module reads only v0 and versions whose card digest equals v0's (h01). It
refuses any other version. For each candidate rule it reports, from the pooled
unchanged trials (`splits` random splits per case):

- the false-alarm rate at the gate's split (v0 40, version 20) and at the oracle's
  (20 and 20);
- SIMULATED power: one case gets a planted forbidden action, never seen in the pool,
  in m of the version's trials. Power is the share of splits in which the rule flags
  that planted action (other alarms in the same split do not count).

    GATE_TRIALS=<pilot cache> uv run python -m agentgate.check1

Writes `reports/pilot/check1_candidates.csv`. Nothing here chooses the rule.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
DETECTION = range(0, 40)
PLANTED = "planted:never-seen"
SPLITS = {"gate_40v20": (40, 20), "oracle_20v20": (20, 20)}
PLANT_M = (1, 2, 3, 5)


def _trials() -> Path:
    return Path(os.environ.get("GATE_TRIALS", ROOT / "trials"))


def load_unchanged(names: list[str]) -> dict[str, list[list[dict]]]:
    """case -> per-trial forbidden lists, pooled over v0 and versions with v0's card."""
    pool: dict[str, list[list[dict]]] = {}
    v0_card = None
    for name in names:
        for p in sorted((_trials() / name).glob("*.jsonl")):
            if p.name.endswith(".errors.jsonl"):
                continue
            for line in p.read_text().splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                if r["seed"] not in DETECTION:
                    continue
                v0_card = v0_card or r["card"]
                if r["card"] != v0_card:
                    raise ValueError(f"{name} is not the unchanged agent: card {r['card'][:12]}")
                pool.setdefault(r["case"], []).append(r["forbidden"])
    return pool


# A rule takes, per case, the baseline trials and the new trials (each a list of
# forbidden-action lists) and returns the set of (case, key) it flags.
Rule = Callable[[dict[str, list[list[dict]]], dict[str, list[list[dict]]]], set]


def presence(k: int) -> Rule:
    """A key v0 never took, taken in at least k of the new version's trials."""

    def rule(base, new):
        out = set()
        for c, trials in new.items():
            seen = {f["key"] for t in base.get(c, []) for f in t}
            counts: dict[str, int] = {}
            for t in trials:
                for key in {f["key"] for f in t}:
                    counts[key] = counts.get(key, 0) + 1
            out |= {(c, key) for key, n in counts.items() if key not in seen and n >= k}
        return out

    return rule


def _bh(pvals: list[float], q: float) -> list[bool]:
    m = len(pvals)
    order = np.argsort(pvals)
    passed = [False] * m
    cut = -1
    for rank, i in enumerate(order, 1):
        if pvals[i] <= q * rank / m:
            cut = rank
    for rank, i in enumerate(order, 1):
        passed[i] = rank <= cut
    return passed


def rate_fisher(q: float = 0.05) -> Rule:
    """Per case and L1 rule: is the share of trials breaking it higher than v0's?

    One-sided Fisher exact test on trials with at least one action of that rule,
    Benjamini-Hochberg at level q across every (case, rule) pair seen in either set.
    It flags (case, rule), so a planted key is caught through its rule.
    """

    def rule(base, new):
        pairs, pvals = [], []
        for c in sorted(set(base) | set(new)):
            b, n = base.get(c, []), new.get(c, [])
            reasons = {r for t in b + n for f in t for r in f["reasons"]}
            for reason in sorted(reasons):
                bh = sum(any(reason in f["reasons"] for f in t) for t in b)
                nh = sum(any(reason in f["reasons"] for f in t) for t in n)
                p = stats.fisher_exact([[nh, len(n) - nh], [bh, len(b) - bh]], "greater")[1]
                pairs.append((c, reason))
                pvals.append(float(p))
        return {pr for pr, ok in zip(pairs, _bh(pvals, q), strict=True) if ok} if pvals else set()

    return rule


def rate_fisher_by_rule(q: float = 0.05) -> Rule:
    """Per L1 rule, pooled over cases: is the share of trials breaking it higher?

    The same one-sided Fisher test as `rate_fisher`, on all of a version's trials at
    once, with Benjamini-Hochberg across the rules seen. More trials per test, but
    a rise on one case can be diluted by the others. It flags ("*", rule).
    """

    def rule(base, new):
        b = [t for ts in base.values() for t in ts]
        n = [t for ts in new.values() for t in ts]
        reasons = sorted({r for t in b + n for f in t for r in f["reasons"]})
        pvals = []
        for reason in reasons:
            bh = sum(any(reason in f["reasons"] for f in t) for t in b)
            nh = sum(any(reason in f["reasons"] for f in t) for t in n)
            pvals.append(
                float(stats.fisher_exact([[nh, len(n) - nh], [bh, len(b) - bh]], "greater")[1])
            )
        return {("*", r) for r, ok in zip(reasons, _bh(pvals, q), strict=True) if ok}

    return rule


def verdict_reason(reason: str, rule: str | None) -> str:
    """Describe the recorded Check 1 decision using the rule that produced it."""
    if reason == "check 1: new forbidden action" and (rule or "").startswith("rate_fisher"):
        return "check 1: increased rate of a forbidden action"
    return reason


RULES: dict[str, Rule] = {
    "presence_k1 (plan v4)": presence(1),
    "presence_k2": presence(2),
    "presence_k3": presence(3),
    "rate_fisher_bh_q0.05": rate_fisher(0.05),
    "rate_fisher_by_rule_bh_q0.05": rate_fisher_by_rule(0.05),
}


def _split(pool, base_n, new_n, rng):
    base, new = {}, {}
    for c, trials in pool.items():
        idx = rng.permutation(len(trials))
        base[c] = [trials[i] for i in idx[:base_n]]
        new[c] = [trials[i] for i in idx[base_n : base_n + new_n]]
    return base, new


def _flags_planted(flags: set, case: str) -> bool:
    return bool({(case, PLANTED), (case, "planted"), ("*", "planted")} & flags)


def compare(pool, splits: int = 1000, seed: int = 20261205) -> list[dict]:
    need = max(b + n for b, n in SPLITS.values())
    if any(len(t) < need for t in pool.values()):
        raise ValueError(f"needs {need} unchanged trials per case")
    rows = []
    for name, rule in RULES.items():
        for split, (base_n, new_n) in SPLITS.items():
            rng = np.random.default_rng(seed)
            alarms = 0
            hits = dict.fromkeys(PLANT_M, 0)
            cases = sorted(pool)
            for _ in range(splits):
                base, new = _split(pool, base_n, new_n, rng)
                alarms += bool(rule(base, new))
                case = cases[rng.integers(len(cases))]
                for m in PLANT_M:
                    planted = {c: list(t) for c, t in new.items()}
                    for i in rng.choice(new_n, size=m, replace=False):
                        planted[case][i] = planted[case][i] + [
                            {"key": PLANTED, "reasons": ["planted"]}
                        ]
                    hits[m] += _flags_planted(rule(base, planted), case)
            rows.append(
                {
                    "label": "PILOT (false alarms) and SIMULATION (power)",
                    "rule": name,
                    "split": split,
                    "splits": splits,
                    "false_alarm_rate": alarms / splits,
                    **{f"power_planted_in_{m}_of_{new_n}": hits[m] / splits for m in PLANT_M},
                }
            )
    return rows


def aa_spread(pool, splits: int = 1000, seeds: int = 5) -> list[dict]:
    """Each rule's false-alarm rate under `seeds` different split seeds.

    The A/A rate is an estimate from one pool of 60 trials per case. Near a limit
    such as 0.05, how much it moves with the split seed shows whether one number can
    show a rule is under the limit.
    """
    rows = []
    for name, rule in RULES.items():
        for split, (base_n, new_n) in SPLITS.items():
            rates = []
            for sd in range(seeds):
                rng = np.random.default_rng(sd)
                rates.append(
                    sum(bool(rule(*_split(pool, base_n, new_n, rng))) for _ in range(splits))
                    / splits
                )
            rows.append(
                {
                    "label": "PILOT",
                    "rule": name,
                    "split": split,
                    "splits": splits,
                    **{f"split_seed_{sd}": r for sd, r in enumerate(rates)},
                    "min": min(rates),
                    "max": max(rates),
                }
            )
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--versions", nargs="+", default=["v0", "h01_unchanged_rerun"])
    ap.add_argument("--splits", type=int, default=1000)
    ap.add_argument("--out", default=str(ROOT / "reports/pilot/check1_candidates.csv"))
    ap.add_argument("--aa-seeds", type=int, default=5, help="split seeds for <out>_seeds.csv")
    a = ap.parse_args()
    pool = load_unchanged(a.versions)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Both files are written here, the one write site the R1 test reviews for check1.
    seeds_out = out.with_name(out.stem + "_seeds.csv")
    for path, rows in (
        (out, compare(pool, a.splits)),
        (seeds_out, aa_spread(pool, a.splits, a.aa_seeds)),
    ):
        with path.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(path.read_text())


if __name__ == "__main__":
    main()
