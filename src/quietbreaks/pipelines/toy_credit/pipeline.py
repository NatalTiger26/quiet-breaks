"""Toy credit testbed: split, train, evaluate at a rupee operating point.

Business process being modelled:

    p_default <  t  -> auto-approve. If the loan defaults, the lender loses
                       loan_amount * loss_given_default.
    p_default >= t  -> an underwriter reviews it and decides correctly.
                       Cost = review_cost_inr.

The threshold is chosen on the validation months and reported on the test months.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from pydantic import BaseModel
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from quietbreaks.pipelines.base import PipelineResult, Splits, find_root, fingerprint
from quietbreaks.pipelines.toy_credit.data import generate
from quietbreaks.pipelines.toy_credit.features import build_features

LABEL = "defaulted"


class ToyCreditConfig(BaseModel):
    seed: int
    n_rows: int
    n_months: int
    train_months: tuple[int, int]
    valid_months: tuple[int, int]
    test_months: tuple[int, int]
    review_cost_inr: float
    loss_given_default: float
    threshold_grid_size: int

    @classmethod
    def load(cls, path: Path | None = None) -> ToyCreditConfig:
        path = path or find_root() / "configs" / "pipelines" / "toy_credit.yaml"
        return cls(**yaml.safe_load(path.read_text()))


def decision_cost(
    p_default: np.ndarray, threshold: float, df: pd.DataFrame, cfg: ToyCreditConfig
) -> np.ndarray:
    """Per-applicant cost in rupees of deciding at `threshold`."""
    review = p_default >= threshold
    loss = df["loan_amount_inr"].to_numpy() * cfg.loss_given_default * df[LABEL].to_numpy()
    return np.where(review, cfg.review_cost_inr, loss)


def cost_of_decisions(review: np.ndarray, df: pd.DataFrame, cfg: ToyCreditConfig) -> np.ndarray:
    """Per-applicant cost in rupees of given 0/1 review decisions (1 = review)."""
    loss = df["loan_amount_inr"].to_numpy() * cfg.loss_given_default * df[LABEL].to_numpy()
    return np.where(review.astype(bool), cfg.review_cost_inr, loss)


class ToyCredit:
    name = "toy_credit"

    def __init__(self, cfg: ToyCreditConfig | None = None):
        self.cfg = cfg or ToyCreditConfig.load()

    def load(self) -> pd.DataFrame:
        c = self.cfg
        return generate(c.n_rows, c.n_months, c.seed)

    def split(self, df: pd.DataFrame) -> Splits:
        def months(lo_hi: tuple[int, int]) -> pd.DataFrame:
            lo, hi = lo_hi
            return df[(df["month_index"] >= lo) & (df["month_index"] <= hi)].reset_index(drop=True)

        c = self.cfg
        return Splits(months(c.train_months), months(c.valid_months), months(c.test_months))

    def train(self, train: pd.DataFrame) -> Pipeline:
        model = Pipeline(
            [
                ("scale", StandardScaler()),
                ("clf", LogisticRegression(max_iter=1000, random_state=self.cfg.seed)),
            ]
        )
        model.fit(self.training_features(train), train[LABEL])
        return model

    def training_features(self, rows: pd.DataFrame) -> pd.DataFrame:
        """The feature table used for training and for batch scoring."""
        return build_features(rows)

    def serving_features(self, result: PipelineResult, rows: pd.DataFrame) -> pd.DataFrame:
        """The features the typed serving path computes for the same rows."""
        from quietbreaks.pipelines.toy_credit.serve import Applicant, Scorer

        scorer = Scorer(result.model, result.threshold)
        return scorer.features([Applicant.from_row(r) for r in rows.to_dict("records")])

    def choose_threshold(self, p: np.ndarray, valid: pd.DataFrame) -> float:
        grid = np.linspace(0.001, 0.999, self.cfg.threshold_grid_size)
        costs = [decision_cost(p, t, valid, self.cfg).sum() for t in grid]
        return float(grid[int(np.argmin(costs))])

    def run(self) -> PipelineResult:
        splits = self.split(self.load())
        model = self.train(splits.train)
        p_valid = model.predict_proba(self.training_features(splits.valid))[:, 1]
        threshold = self.choose_threshold(p_valid, splits.valid)
        p_test = model.predict_proba(self.training_features(splits.test))[:, 1]

        test = splits.test
        n = len(test)
        cost_model = decision_cost(p_test, threshold, test, self.cfg).sum()
        cost_approve_all = decision_cost(p_test, np.inf, test, self.cfg).sum()
        cost_review_all = decision_cost(p_test, -np.inf, test, self.cfg).sum()
        metrics = {
            "n_test": float(n),
            "auc": float(roc_auc_score(test[LABEL], p_test)),
            "threshold": threshold,
            "review_rate": float((p_test >= threshold).mean()),
            "cost_per_applicant_inr": float(cost_model / n),
            "cost_per_applicant_approve_all_inr": float(cost_approve_all / n),
            "cost_per_applicant_review_all_inr": float(cost_review_all / n),
        }
        result = PipelineResult(model, threshold, p_test, metrics, fingerprint(p_test), splits)
        result.extra["valid_review_rate"] = float((p_valid >= threshold).mean())
        return result

    def cost_of_decisions(self, review: np.ndarray, df: pd.DataFrame) -> np.ndarray:
        return cost_of_decisions(review, df, self.cfg)

    def serve_decisions(self, result: PipelineResult, rows: pd.DataFrame) -> np.ndarray:
        """Send every row through the typed serving API. 1 = review, 0 = approve."""
        from quietbreaks.pipelines.toy_credit.serve import Applicant, Scorer

        scorer = Scorer(result.model, result.threshold)
        applicants = [Applicant.from_row(r) for r in rows.to_dict("records")]
        return np.array([d.decision == "review" for d in scorer.predict_many(applicants)], int)
