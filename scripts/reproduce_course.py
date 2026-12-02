"""Check our claims rebuild against the course's own protocol and reference numbers.

Course protocol (Lab 8 and Lab 11): train on months 0 to 11, choose the
cost-optimal threshold on the holdout (months 12 to 13), point-in-time
claims_in_last_90d. Our testbed instead chooses the threshold on months 10 to
11. This script runs the course protocol so the two can be compared.

    uv run python scripts/reproduce_course.py

Writes results/claims/course_reproduction.json. The course reference numbers
below are quoted from the course handouts (Lab 8 README, Lab 11 README). They
are the course's numbers, not ours.
"""

from __future__ import annotations

import json

import numpy as np
from sklearn.metrics import roc_auc_score

from quietbreaks.pipelines.base import find_root, fingerprint
from quietbreaks.pipelines.claims.data import history_of
from quietbreaks.pipelines.claims.features import build_features
from quietbreaks.pipelines.claims.pipeline import GRID, LABEL, Claims, ClaimsConfig

COURSE_REFERENCE = {
    "source": "course handouts: labs/lab08/README.md and labs/lab11/README.md",
    "lab11_point_in_time_retrain": {"threshold": 0.017, "cost_per_claim_inr": 498},
    "lab08_batch_feature_model": {"auc": 0.9218, "threshold": 0.018, "cost_per_claim_inr": 466},
}


def main() -> None:
    cfg = ClaimsConfig.load()
    cfg = cfg.model_copy(update={"train_months": (0, 11), "valid_months": (12, 13)})
    tb = Claims(cfg)
    df = tb.load()
    history = history_of(df)
    train = df[df.month_index <= 11]
    hold = df[df.month_index.between(12, 13)].reset_index(drop=True)
    model = tb.train(train, history)
    p = model.predict_proba(build_features(hold, history))[:, 1]
    costs = np.array([tb.cost_of_decisions(p >= t, hold).sum() for t in GRID])
    i = int(np.argmin(costs))
    review = p >= GRID[i]
    ours = {
        "auc": float(roc_auc_score(hold[LABEL].astype(int), p)),
        "threshold": float(GRID[i]),
        "cost_per_claim_inr": float(costs[i] / len(hold)),
        "automation_rate": float(1 - review.mean()),
        "n_holdout": len(hold),
        "prediction_fingerprint": fingerprint(p),
    }
    out = find_root() / "results" / "claims" / "course_reproduction.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"ours_course_protocol": ours, "course": COURSE_REFERENCE}, indent=2) + "\n"
    )
    print(json.dumps(ours, indent=2))
    print(f"wrote {out.relative_to(find_root())}")


if __name__ == "__main__":
    main()
