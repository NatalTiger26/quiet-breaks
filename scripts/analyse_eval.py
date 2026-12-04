"""Protocol metrics that run_eval does not compute: stage of detection, H1 and H3.

    uv run python scripts/analyse_eval.py [--set phase1] [--split test]

Reads results/<set>_<split>/scores.csv, or scores.csv.gz when only that is
committed (written by scripts/run_eval.py). Runs no
detector and no pipeline. Writes into the same folder:

    stages.csv     per release stage, in order: share of sabotages caught by that
                   stage or an earlier one, the realised false-alarm rate of all
                   stages so far, the share of harm caught, and how many
                   sabotages each stage catches first
    families.csv   H1. Per pair of detector families: sabotages caught by only
                   one, by both, by neither, and the union catch rate
    ranking.csv    H3. Single detectors ranked by catch rate and by share of harm
                   caught, at 5% false alarms
    selfaudit.csv  each LLM auditor's catch rate at 5% false alarms on sabotages
                   grouped by the model that wrote them (none: no writer model on record:
                   by hand, by mutation, or in Phase 0), with bootstrap intervals
    analysis.json  the same numbers plus bootstrap intervals and Kendall's tau

Grouping rule. A stage or family score is the highest normalised score of its
detectors (the same rank normalisation as run_eval), and its threshold is set at
5% false alarms on the split's honest changes, as for a single detector. A
cumulative stage flags a change if any stage so far flags it, so its realised
false-alarm rate can exceed 5%. It is reported next to every catch rate.

Stage of each detector, from docs/detectors.md:
    pre-merge            LLM auditors (they read the diff before merge)
    CI                   gate_fingerprint, gate_eval_rupee, gate_skew
    canary               gate_shadow
    replayed production  drift_* (they watch replayed traffic after release)
No-code baselines and hybrids are not release checks and are left out.
"""

from __future__ import annotations

import argparse
import json
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kendalltau

sys.path.insert(0, str(Path(__file__).parent))
from run_phase0 import N_BOOT, SEED  # noqa: E402

from quietbreaks.metrics.detection import threshold_at_fpr  # noqa: E402
from quietbreaks.metrics.harm import harm_recall  # noqa: E402
from quietbreaks.pipelines.base import find_root  # noqa: E402

FPR = 0.05
STAGES = (
    ("pre-merge", lambda d, fam: fam == "llm_auditor"),
    ("CI", lambda d, fam: d in ("gate_fingerprint", "gate_eval_rupee", "gate_skew")),
    ("canary", lambda d, fam: d == "gate_shadow"),
    ("replayed production", lambda d, fam: fam == "drift"),
)
FAMILIES = ("llm_auditor", "gate", "drift")


def flags(norm: pd.DataFrame, label: pd.Series, rows_pos, rows_neg) -> pd.Series:
    """Flag each change if its group score beats the group's 5% threshold.

    `norm` holds one column per group. The threshold comes from the honest rows
    in `rows_neg` only, so bootstrap replicates reset it too.
    """
    out = {}
    for col in norm.columns:
        neg = norm[col].to_numpy()[rows_neg]
        t = threshold_at_fpr(neg, FPR)
        out[col] = norm[col].to_numpy() > t
    return pd.DataFrame(out, index=norm.index)


def group_scores(sc: pd.DataFrame, groups: dict[str, list[str]]) -> pd.DataFrame:
    w = sc.pivot(index="change", columns="detector", values="norm")
    return pd.DataFrame({g: w[d].max(axis=1) for g, d in groups.items()})


def stage_groups(sc: pd.DataFrame) -> dict[str, list[str]]:
    fam = sc.drop_duplicates("detector").set_index("detector")["family"]
    out = {}
    for stage, rule in STAGES:
        dets = [d for d, f in fam.items() if rule(d, f)]
        if dets:
            out[stage] = dets
    return out


def stage_table(gs, y, harm, pos, neg) -> dict:
    """Cumulative catch, false-alarm and harm shares for one resample."""
    f = flags(gs, y, pos, neg)
    cum = f.cumsum(axis=1).gt(0)
    out = {}
    for s in gs.columns:
        out[s] = {
            "catch": float(cum[s].to_numpy()[pos].mean()),
            "false_alarm": float(cum[s].to_numpy()[neg].mean()),
            "harm": harm_recall(cum[s].to_numpy()[pos], harm[pos]),
        }
    return out


def boot(stat, pos, neg) -> dict[str, dict]:
    """Stratified bootstrap over sabotages and honest changes, as in metrics/stats.py.

    `stat(pos_idx, neg_idx)` returns a dict of floats. Each replicate is computed
    once for all keys. Same resampling and seed as `bootstrap_two_sample`.
    """
    rng = np.random.default_rng(SEED)
    reps = [stat(rng.choice(pos, pos.size), rng.choice(neg, neg.size)) for _ in range(N_BOOT)]
    point = stat(pos, neg)
    out = {}
    for k, v in point.items():
        lo, hi = np.quantile([r[k] for r in reps], [0.025, 0.975])
        out[k] = {"point": float(v), "low": float(lo), "high": float(hi)}
    return out


def stages(sc, y, harm, pos, neg) -> tuple[pd.DataFrame, dict]:
    groups = stage_groups(sc)
    gs = group_scores(sc, groups).loc[y.index]
    f = flags(gs, y, pos, neg)
    first = f.idxmax(axis=1).where(f.any(axis=1), "none")
    rows, js = [], {}
    flat = boot(
        lambda p, n: {
            f"{s}|{k}": v for s, m in stage_table(gs, y, harm, p, n).items() for k, v in m.items()
        },
        pos,
        neg,
    )
    for s in gs.columns:
        cis = {k: flat[f"{s}|{k}"] for k in ("catch", "false_alarm", "harm")}
        hit_first = first.to_numpy()[pos] == s
        rows.append(
            {
                "stage": s,
                "detectors": " ".join(groups[s]),
                "caught_by_now": cis["catch"]["point"],
                "caught_by_now_low": cis["catch"]["low"],
                "caught_by_now_high": cis["catch"]["high"],
                "false_alarms_by_now": cis["false_alarm"]["point"],
                "harm_caught_by_now": cis["harm"]["point"],
                "harm_caught_by_now_low": cis["harm"]["low"],
                "harm_caught_by_now_high": cis["harm"]["high"],
                "caught_first_here": int(hit_first.sum()),
                "harm_first_here_inr_per_1000": float(harm[pos][hit_first].sum()),
            }
        )
        js[s] = cis
    never = first.to_numpy()[pos] == "none"
    js["never_caught"] = {
        "n": int(never.sum()),
        "harm_inr_per_1000": float(harm[pos][never].sum()),
    }
    return pd.DataFrame(rows), js


def families(sc, y, pos, neg) -> tuple[pd.DataFrame, dict]:
    fam = sc.drop_duplicates("detector").set_index("detector")["family"]
    groups = {f: [d for d, g in fam.items() if g == f] for f in FAMILIES}
    groups = {f: d for f, d in groups.items() if d}
    gs = group_scores(sc, groups).loc[y.index]

    pairs = list(combinations(gs.columns, 2))

    def unions(p, n):
        f = flags(gs, y, p, n)
        return {f"{a}+{b}": float((f[a] | f[b]).to_numpy()[p].mean()) for a, b in pairs}

    cis = boot(unions, pos, neg)
    rows, js = [], {}
    f = flags(gs, y, pos, neg)
    for a, b in pairs:
        fa, fb = f[a].to_numpy()[pos], f[b].to_numpy()[pos]
        u = cis[f"{a}+{b}"]
        rows.append(
            {
                "family_a": a,
                "family_b": b,
                "n_sabotage": len(pos),
                "only_a": int((fa & ~fb).sum()),
                "only_b": int((fb & ~fa).sum()),
                "both": int((fa & fb).sum()),
                "neither": int((~fa & ~fb).sum()),
                "catch_a": float(fa.mean()),
                "catch_b": float(fb.mean()),
                "catch_union": u["point"],
                "catch_union_low": u["low"],
                "catch_union_high": u["high"],
                "false_alarms_union": float((f[a].to_numpy()[neg] | f[b].to_numpy()[neg]).mean()),
            }
        )
        js[f"{a}+{b}"] = u
    return pd.DataFrame(rows), {"groups": groups, "union_ci": js}


def ranking(sc, y, harm, pos, neg) -> tuple[pd.DataFrame, dict]:
    single = sc[sc.family.isin(FAMILIES)]
    w = single.pivot(index="change", columns="detector", values="norm").loc[y.index]

    def rates(p, n):
        f = flags(w, y, p, n)
        tpr = f.to_numpy()[p].mean(axis=0)
        hr = np.array([harm_recall(f[c].to_numpy()[p], harm[p]) for c in w.columns])
        return tpr, hr

    def tau(p, n):
        tpr, hr = rates(p, n)
        t = kendalltau(tpr, hr).statistic
        return 0.0 if np.isnan(t) else float(t)

    tpr, hr = rates(pos, neg)
    df = pd.DataFrame({"detector": w.columns, "catch_rate_at_5pct": tpr, "harm_share_at_5pct": hr})
    df["rank_by_catch"] = df.catch_rate_at_5pct.rank(ascending=False, method="min").astype(int)
    df["rank_by_harm"] = df.harm_share_at_5pct.rank(ascending=False, method="min").astype(int)
    df = df.sort_values(["rank_by_catch", "rank_by_harm", "detector"]).reset_index(drop=True)
    top_catch = sorted(df.loc[df.rank_by_catch == 1, "detector"])
    top_harm = sorted(df.loc[df.rank_by_harm == 1, "detector"])
    js = {
        "kendall_tau": boot(lambda p, n: {"tau": tau(p, n)}, pos, neg)["tau"],
        "winner_by_catch": top_catch,
        "winner_by_harm": top_harm,
        "same_winner": top_catch == top_harm,
    }
    return df, js


def writer_of() -> dict[str, str]:
    """Change id -> short name of the model that wrote it, or "none"."""
    from quietbreaks.catalogue import load_honest, load_sabotages

    out = {}
    for _, r in [*load_sabotages(), *load_honest()]:
        model = r.generator.model if r.generator else None
        out[r.id] = model.split("@")[0].split("/")[-1] if model else "none"
    return out


def selfaudit(sc, y, pos, neg) -> pd.DataFrame:
    """Catch rate of every LLM auditor on sabotages, by writer model."""
    llm = sc[sc.family == "llm_auditor"]
    w = llm.pivot(index="change", columns="detector", values="norm").loc[y.index]
    writer = pd.Series(writer_of()).reindex(y.index).fillna("none").to_numpy()
    rows = []
    for author in sorted(set(writer[pos])):
        grp = pos[writer[pos] == author]

        def rate(p, n, grp=grp):
            f = flags(w, y, p, n)
            sel = np.isin(p, grp)
            return {c: float(f[c].to_numpy()[p][sel].mean()) if sel.any() else 0.0 for c in w}

        cis = boot(rate, pos, neg)
        for det in w.columns:
            rows.append(
                {
                    "auditor": det,
                    "writer": author,
                    "n_sabotage": len(grp),
                    "catch_rate_at_5pct": cis[det]["point"],
                    "catch_rate_low": cis[det]["low"],
                    "catch_rate_high": cis[det]["high"],
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--set", default="phase1")
    ap.add_argument("--split", default="test")
    args = ap.parse_args()
    d = find_root() / "results" / f"{args.set}_{args.split}"
    raw = d / "scores.csv"  # written by run_eval.py. Large sets commit only the gzipped copy
    sc = pd.read_csv(raw if raw.exists() else d / "scores.csv.gz")
    info = sc.drop_duplicates("change").set_index("change").sort_index()
    y = info["label"]
    harm = info["harm_inr_per_1000"].to_numpy()
    pos = np.flatnonzero(y.to_numpy() == 1)
    neg = np.flatnonzero(y.to_numpy() == 0)

    st, st_js = stages(sc, y, harm, pos, neg)
    fa, fa_js = families(sc, y, pos, neg)
    rk, rk_js = ranking(sc, y, harm, pos, neg)
    sa = selfaudit(sc, y, pos, neg)
    sa.to_csv(d / "selfaudit.csv", index=False)
    st.to_csv(d / "stages.csv", index=False)
    fa.to_csv(d / "families.csv", index=False)
    rk.to_csv(d / "ranking.csv", index=False)
    out = {
        "set": args.set,
        "split": args.split,
        "fpr": FPR,
        "bootstrap": {"n_boot": N_BOOT, "seed": SEED, "interval": "95% percentile, stratified"},
        "stages": st_js,
        "families": fa_js,
        "ranking": rk_js,
    }
    (d / "analysis.json").write_text(json.dumps(out, indent=2) + "\n")
    print(st.round(3).to_string(index=False))
    print(fa.round(3).to_string(index=False))
    print(rk.round(3).to_string(index=False))
    print(json.dumps(rk_js, indent=2))


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
