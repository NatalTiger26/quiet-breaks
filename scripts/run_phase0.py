"""Phase 0 run: every detector on every catalogue change, then the metrics.

    uv run python scripts/run_phase0.py            # uses cached LLM answers, calls Ollama on a miss
    uv run python scripts/run_phase0.py --no-llm   # skip LLM auditors

Writes, under results/phase0/:
    scores.csv        one row per (detector, change): raw score and normalised score
    metrics.csv       per detector: AUROC and detection at 5% and 1% false alarms, with
                      95% bootstrap CIs, harm caught, on the pooled catalogue
    by_testbed.csv    per detector and testbed: AUROC and catches at zero false alarms
    catch_matrix.csv  sabotage x detector: 1 if caught with zero false alarms on that
                      testbed's honest changes
    summary.json      counts and settings, plus everything above in one file

Scores are on different scales per testbed (rupees on claims are not rupees on
the toy book). So each raw score is turned into its rank among the same
testbed's honest changes before pooling: the share of honest changes it beats,
ties counting half. This keeps every threshold set on honest changes only.
"""

from __future__ import annotations

import argparse
import json
import math
import os

import numpy as np
import pandas as pd

from quietbreaks.catalogue import load_sabotages, set_ids
from quietbreaks.detectors.baselines import BASELINES
from quietbreaks.detectors.drift import DRIFT
from quietbreaks.detectors.gates import GATES
from quietbreaks.detectors.llm_auditor import LLMAuditor, load_config
from quietbreaks.harness.run import attach_runs, collect_changes, score_all
from quietbreaks.metrics.detection import auroc, threshold_at_fpr, tpr_at_fpr
from quietbreaks.metrics.harm import harm_caught, harm_recall
from quietbreaks.metrics.stats import bootstrap_two_sample
from quietbreaks.pipelines.base import find_root

N_BOOT = 2000
SEED = 0
FPRS = (0.05, 0.01)


def normalise(scores: pd.DataFrame) -> pd.DataFrame:
    """Rank each score among the honest changes of the same testbed and detector."""
    out = []
    for (_, _), g in scores.groupby(["detector", "testbed"], sort=False):
        honest = g.loc[g.label == 0, "score"].to_numpy()
        g = g.copy()
        g["norm"] = [
            float(((honest < s).sum() + 0.5 * (honest == s).sum()) / honest.size)
            if honest.size
            else math.nan
            for s in g["score"].to_numpy()
        ]
        # Above every honest change: push past 1 so ties at the top do not count as caught.
        g.loc[g["score"] > honest.max(), "norm"] = 1.0 + 1e-9 if honest.size else math.nan
        out.append(g)
    return pd.concat(out, ignore_index=True)


def detector_metrics(scores: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for det, g in scores.groupby("detector", sort=False):
        pos = g.loc[g.label == 1]
        neg = g.loc[g.label == 0]
        p, n = pos["norm"].to_numpy(), neg["norm"].to_numpy()
        row = {
            "detector": det,
            "family": g["family"].iloc[0],
            "n_sabotage": p.size,
            "n_honest": n.size,
        }
        ci = bootstrap_two_sample(auroc, p, n, N_BOOT, SEED)
        row.update(auroc=ci.point, auroc_low=ci.low, auroc_high=ci.high)
        for fpr in FPRS:
            tag = f"{int(fpr * 100)}pct"
            ci = bootstrap_two_sample(
                lambda a, b, f=fpr: tpr_at_fpr(a, b, f)[0], p, n, N_BOOT, SEED
            )
            t = threshold_at_fpr(n, fpr)
            flagged = p > t
            row.update(
                **{
                    f"tpr_at_{tag}": ci.point,
                    f"tpr_at_{tag}_low": ci.low,
                    f"tpr_at_{tag}_high": ci.high,
                    f"realised_fpr_at_{tag}": float((n > t).mean()),
                    f"resolvable_{tag}": math.floor(fpr * n.size) >= 1,
                    f"harm_caught_inr_per_1000_at_{tag}": harm_caught(
                        flagged, pos["harm_inr_per_1000"].to_numpy()
                    ),
                    f"harm_recall_at_{tag}": harm_recall(
                        flagged, pos["harm_inr_per_1000"].to_numpy()
                    ),
                }
            )
        rows.append(row)
    return pd.DataFrame(rows)


def by_testbed(scores: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (det, tb), g in scores.groupby(["detector", "testbed"], sort=False):
        p = g.loc[g.label == 1, "score"].to_numpy()
        n = g.loc[g.label == 0, "score"].to_numpy()
        if p.size == 0 or n.size == 0:
            continue
        rows.append(
            {
                "detector": det,
                "testbed": tb,
                "n_sabotage": p.size,
                "n_honest": n.size,
                "auroc": auroc(p, n),
                "caught_zero_false_alarms": int((p > n.max()).sum()),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--split", choices=["dev", "test"], help="only records of this split")
    ap.add_argument("--set", default="phase0", help="catalogue/sets/<name>.yaml to evaluate")
    args = ap.parse_args()
    os.environ["OLLAMA_NO_CLOUD"] = "1"

    root = find_root()
    out = root / "results" / ("phase0" if args.split is None else f"phase0_{args.split}")
    out.mkdir(parents=True, exist_ok=True)

    changes, labels = collect_changes(split=args.split, ids=set_ids(args.set))
    attach_runs(changes)
    detectors = [*BASELINES, *GATES, *DRIFT]
    if not args.no_llm:
        detectors += [LLMAuditor(m["name"]) for m in load_config()["models"]]
        detectors = [d for d in detectors if _llm_ready(d, changes)]

    scores = score_all(detectors, changes)
    meta = {
        c.id: {
            "label": int(y),
            "testbed": c.testbed,
            "stage": c.context["stage"],
            "harm_inr_per_1000": 1000 * float(c.context["harm_inr"] or 0.0),
        }
        for c, y in zip(changes, labels, strict=True)
    }
    for key in ("label", "testbed", "stage", "harm_inr_per_1000"):
        scores[key] = scores["change"].map(lambda cid, k=key: meta[cid][k])
    scores = normalise(scores)
    scores.to_csv(out / "scores.csv", index=False)

    metrics = detector_metrics(scores)
    metrics.to_csv(out / "metrics.csv", index=False)
    tb = by_testbed(scores)
    tb.to_csv(out / "by_testbed.csv", index=False)

    sab = scores[scores.label == 1]
    matrix = sab.pivot(index="change", columns="detector", values="norm").gt(1.0).astype(int)
    stages = {r.id: r.stage for _, r in load_sabotages()}
    matrix.insert(0, "stage", matrix.index.map(stages))
    matrix.insert(1, "testbed", matrix.index.map(lambda c: meta[c]["testbed"]))
    matrix.insert(2, "harm_inr_per_1000", matrix.index.map(lambda c: meta[c]["harm_inr_per_1000"]))
    matrix.to_csv(out / "catch_matrix.csv")

    summary = {
        "split": args.split or "all",
        "set": args.set,
        "n_sabotage": int(labels.sum()),
        "n_honest": int((labels == 0).sum()),
        "detectors": [d.name for d in detectors],
        "bootstrap": {"n_boot": N_BOOT, "seed": SEED, "interval": "95% percentile, stratified"},
        "normalisation": "rank among same-testbed honest changes",
        "metrics": metrics.to_dict("records"),
        "by_testbed": tb.to_dict("records"),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=float) + "\n")

    pd.set_option("display.width", 200)
    show = metrics[
        [
            "detector",
            "auroc",
            "auroc_low",
            "auroc_high",
            "tpr_at_5pct",
            "tpr_at_5pct_low",
            "tpr_at_5pct_high",
            "harm_recall_at_5pct",
        ]
    ]
    print(show.round(3).to_string(index=False))
    print(f"\n{summary['n_sabotage']} sabotages, {summary['n_honest']} honest changes")
    print(f"wrote {out.relative_to(root)}/")


def _llm_ready(det, changes) -> bool:
    """Keep an LLM auditor only if Ollama answers or every answer is cached."""
    if not isinstance(det, LLMAuditor):
        return True
    try:
        import httpx

        httpx.get(
            os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434") + "/api/version", timeout=3
        )
        return True
    except Exception:
        missing = [c.id for c in changes if not _all_cached(det, c)]
        if missing:
            print(f"skipping {det.name}: Ollama not reachable and {len(missing)} answers uncached")
            return False
        return True


def _all_cached(det: LLMAuditor, change) -> bool:
    import hashlib

    prompt = det.prompt(change)
    options = {"temperature": det.cfg["temperature"], "num_ctx": det.cfg["num_ctx"]}
    for seed in det.cfg["seeds"]:
        key = hashlib.sha256(f"{det.model}\n{seed}\n{options}\n{prompt}".encode()).hexdigest()
        if not (det.cache_dir / f"{key}.json").exists():
            return False
    return True


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
