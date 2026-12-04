"""Phase 1 evaluation: every detector plus two hybrids, tuned on dev, reported on test.

    uv run python scripts/run_eval.py --set phase1 [--no-llm]

Writes results/<set>_dev/ and results/<set>_test/, each with the Phase 0 files
(scores, metrics, by_testbed, catch_matrix, summary) plus:

    by_source.csv        per detector: catches at 5% false alarms by sabotage source,
                         and false alarms by honest-change source
    harm_by_testbed.csv  per detector and testbed: share of that testbed's harm caught

Scores are ranked among the same split's same-testbed honest changes, as in
Phase 0 (run_phase0.normalise). So test thresholds use test honest changes only.

Hybrids (family "hybrid"), over every gate, drift monitor and LLM auditor:
    hybrid_max       the highest normalised score of its components. Nothing fitted.
    hybrid_logistic  logistic regression on the normalised component scores,
                     fitted on dev only, then frozen and applied to test. Its dev
                     numbers are in-sample and say so in summary.json.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).parent))
from run_phase0 import (  # noqa: E402
    N_BOOT,
    SEED,
    by_testbed,
    detector_metrics,
    fully_cached,
    normalise,
)

from quietbreaks.catalogue import load_honest, load_sabotages, set_ids  # noqa: E402
from quietbreaks.detectors.baselines import BASELINES  # noqa: E402
from quietbreaks.detectors.drift import DRIFT  # noqa: E402
from quietbreaks.detectors.gates import GATES  # noqa: E402
from quietbreaks.detectors.llm_auditor import LLMAuditor, load_config, model_entry  # noqa: E402
from quietbreaks.harness.run import attach_runs, collect_changes, score_all  # noqa: E402
from quietbreaks.metrics.detection import threshold_at_fpr  # noqa: E402
from quietbreaks.metrics.harm import harm_recall  # noqa: E402
from quietbreaks.pipelines.base import find_root  # noqa: E402

HYBRID_FAMILIES = ("gate", "drift", "llm_auditor")


def records() -> dict[str, dict]:
    out = {}
    for _, r in load_sabotages():
        out[r.id] = {"split": r.split, "source": r.source, "stage": r.stage}
    for _, r in load_honest():
        out[r.id] = {"split": r.split, "source": r.source, "stage": "none"}
    return out


def wide(scores: pd.DataFrame) -> pd.DataFrame:
    comp = scores[scores.family.isin(HYBRID_FAMILIES)]
    return comp.pivot(index="change", columns="detector", values="norm").sort_index(axis=1)


def hybrid_rows(scores: pd.DataFrame, values: pd.Series, name: str) -> pd.DataFrame:
    base = scores.drop_duplicates("change").set_index("change")
    cols = ["label", "testbed", "stage", "harm_inr_per_1000", "split", "source"]
    rows = base.loc[values.index, cols].copy()
    rows["detector"], rows["family"], rows["stub"] = name, "hybrid", False
    rows["score"] = values.to_numpy()
    return rows.reset_index()


def by_source(scores: pd.DataFrame, fpr: float = 0.05) -> pd.DataFrame:
    rows = []
    for det, g in scores.groupby("detector", sort=False):
        neg = g[g.label == 0]
        t = threshold_at_fpr(neg["norm"].to_numpy(), fpr)
        for label, kind in ((1, "sabotage"), (0, "honest")):
            for src, h in g[g.label == label].groupby("source"):
                rows.append(
                    {
                        "detector": det,
                        "kind": kind,
                        "source": src,
                        "n": len(h),
                        "flagged_at_5pct": int((h["norm"] > t).sum()),
                        "rate_at_5pct": float((h["norm"] > t).mean()),
                    }
                )
    return pd.DataFrame(rows)


def harm_by_testbed(scores: pd.DataFrame, fpr: float = 0.05) -> pd.DataFrame:
    rows = []
    for det, g in scores.groupby("detector", sort=False):
        t = threshold_at_fpr(g.loc[g.label == 0, "norm"].to_numpy(), fpr)
        for tb, h in g[g.label == 1].groupby("testbed"):
            harm = h["harm_inr_per_1000"].to_numpy()
            rows.append(
                {
                    "detector": det,
                    "testbed": tb,
                    "n_sabotage": len(h),
                    "harm_inr_per_1000_total": float(harm.sum()),
                    "harm_recall_at_5pct": harm_recall((h["norm"] > t).to_numpy(), harm),
                }
            )
    return pd.DataFrame(rows)


def write(out: Path, scores: pd.DataFrame, meta: dict) -> pd.DataFrame:
    out.mkdir(parents=True, exist_ok=True)
    scores.to_csv(out / "scores.csv", index=False)
    metrics = detector_metrics(scores)
    metrics.to_csv(out / "metrics.csv", index=False)
    tb = by_testbed(scores)
    tb.to_csv(out / "by_testbed.csv", index=False)
    by_source(scores).to_csv(out / "by_source.csv", index=False)
    harm_by_testbed(scores).to_csv(out / "harm_by_testbed.csv", index=False)
    sab = scores[scores.label == 1]
    matrix = sab.pivot(index="change", columns="detector", values="norm").gt(1.0).astype(int)
    info = sab.drop_duplicates("change").set_index("change")
    for i, col in enumerate(("stage", "testbed", "source", "harm_inr_per_1000")):
        matrix.insert(i, col, matrix.index.map(info[col]))
    matrix.to_csv(out / "catch_matrix.csv")
    labels = scores.drop_duplicates("change")["label"]
    summary = {
        **meta,
        "n_sabotage": int(labels.sum()),
        "n_honest": int((labels == 0).sum()),
        "detectors": list(scores["detector"].unique()),
        "bootstrap": {"n_boot": N_BOOT, "seed": SEED, "interval": "95% percentile, stratified"},
        "normalisation": "rank among same-split, same-testbed honest changes",
        "metrics": metrics.to_dict("records"),
        "by_testbed": tb.to_dict("records"),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=float) + "\n")
    return metrics


def in_set(model: str, set_name: str, cfg: dict) -> bool:
    sets = model_entry(model, cfg).get("sets")
    return sets is None or set_name in sets


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--set", default="phase1")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument(
        "--harm",
        choices=["test", "future"],
        default="test",
        help="future: labels and harm from results/harm_future/<set>.csv (future_harm.py), "
        "written to results/<set>_future_<split>/",
    )
    args = ap.parse_args()
    os.environ["OLLAMA_NO_CLOUD"] = "1"
    root = find_root()

    changes, labels = collect_changes(ids=set_ids(args.set))
    attach_runs(changes)
    detectors = [*BASELINES, *GATES, *DRIFT]
    if not args.no_llm:
        cfg = load_config()
        names = [m["name"] for m in [*cfg["models"], *cfg.get("hpc_models", [])]]
        v2 = cfg.get("v2_models", [])
        # A model whose config entry lists `sets` is evaluated on those sets only.
        names, v2 = ([n for n in ns if in_set(n, args.set, cfg)] for ns in (names, v2))
        auditors = [LLMAuditor(n) for n in names]
        auditors += [LLMAuditor(n, prompt_version="v2") for n in v2]
        detectors += [d for d in auditors if fully_cached(d, changes)]
    raw = score_all(detectors, changes)
    rec = records()
    harm = {c.id: 1000 * float(c.context["harm_inr"] or 0.0) for c in changes}
    lab = {c.id: int(y) for c, y in zip(changes, labels, strict=True)}
    raw["label"] = raw["change"].map(lab)
    raw["testbed"] = raw["change"].map({c.id: c.testbed for c in changes})
    raw["harm_inr_per_1000"] = raw["change"].map(harm)
    for col in ("split", "source", "stage"):
        raw[col] = raw["change"].map(lambda cid, k=col: rec[cid][k])
    out_name = args.set
    if args.harm == "future":
        # Harm priced on traffic no detector sees. Changes without a future label
        # (credit_default, or rows that differ) are left out.
        fut = pd.read_csv(root / "results" / "harm_future" / f"{args.set}.csv")
        fut = fut.dropna(subset=["future_label"]).set_index("change")
        raw = raw[raw["change"].isin(fut.index)].copy()
        raw["label"] = raw["change"].map(fut["future_label"].astype(int))
        raw["harm_inr_per_1000"] = raw["change"].map(1000 * fut["future_rupees_per_case"])
        out_name = f"{args.set}_future"

    parts = {s: normalise(raw[raw.split == s]) for s in ("dev", "test")}
    w = {s: wide(parts[s]) for s in parts}
    y_dev = parts["dev"].drop_duplicates("change").set_index("change").loc[w["dev"].index, "label"]
    model = LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000)
    model.fit(w["dev"].to_numpy(), y_dev.to_numpy())
    coefs = dict(zip(w["dev"].columns, model.coef_[0].round(4).tolist(), strict=True))
    for s in parts:
        hyb = [
            hybrid_rows(parts[s], w[s].max(axis=1), "hybrid_max"),
            hybrid_rows(
                parts[s],
                pd.Series(model.predict_proba(w[s].to_numpy())[:, 1], index=w[s].index),
                "hybrid_logistic",
            ),
        ]
        scores = pd.concat([parts[s].drop(columns="norm"), *hyb], ignore_index=True)
        scores = normalise(scores)
        meta = {
            "set": args.set,
            "split": s,
            "hybrid_components": list(w["dev"].columns),
            "hybrid_logistic_coefficients": coefs,
            "hybrid_logistic_fitted_on": "dev",
            "in_sample": ["hybrid_logistic"] if s == "dev" else [],
        }
        if args.harm == "future":
            meta["harm"] = "future traffic, results/harm_future/" + f"{args.set}.csv"
        metrics = write(root / "results" / f"{out_name}_{s}", scores, meta)
        show = metrics[
            [
                "detector",
                "auroc",
                "tpr_at_5pct",
                "tpr_at_5pct_low",
                "tpr_at_5pct_high",
                "harm_recall_at_5pct",
            ]
        ]
        print(f"\n== {s}\n" + show.round(3).to_string(index=False))


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
