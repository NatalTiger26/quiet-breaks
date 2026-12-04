"""Claims testbed: split, train, evaluate at a rupee operating point.

Business process (course data card):

    p_reject <  t  -> auto-approve. If the claim should have been rejected,
                      Aurora pays it out: cost = claim_amount.
    p_reject >= t  -> an assessor reviews it and decides correctly: cost = Rs 500.

The threshold is chosen on the validation months and reported on the test months.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from pydantic import BaseModel
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

from quietbreaks.pipelines.base import PipelineResult, Splits, find_root, fingerprint
from quietbreaks.pipelines.claims.data import history_of, load_claims
from quietbreaks.pipelines.claims.features import build_features

LABEL = "rejected"
GRID = np.unique(np.concatenate([np.linspace(0.001, 0.999, 999), [0.5]]))


class ModelParams(BaseModel):
    max_iter: int
    learning_rate: float


class ClaimsConfig(BaseModel):
    seed: int
    max_month: int
    train_months: tuple[int, int]
    valid_months: tuple[int, int]
    test_months: tuple[int, int]
    review_cost_inr: float
    model: ModelParams

    @classmethod
    def load(cls, path: Path | None = None) -> ClaimsConfig:
        path = path or find_root() / "configs" / "pipelines" / "claims.yaml"
        return cls(**yaml.safe_load(path.read_text()))


def cost_of_decisions(review: np.ndarray, df: pd.DataFrame, review_cost: float) -> np.ndarray:
    """Per-claim cost in rupees of 0/1 review decisions (1 = sent to an assessor)."""
    paid_out = df["claim_amount"].to_numpy() * df[LABEL].to_numpy().astype(bool)
    return np.where(review.astype(bool), review_cost, paid_out)


def automation_ratio(review: np.ndarray, df: pd.DataFrame) -> float:
    """Auto-approval rate of hi-en claims divided by that of en claims (four-fifths rule)."""
    auto = ~review.astype(bool)
    lang = df["language"].to_numpy()
    en, hi = auto[lang == "en"].mean(), auto[lang == "hi-en"].mean()
    return float(hi / en) if en > 0 else float("nan")


class Claims:
    name = "claims"

    def __init__(self, cfg: ClaimsConfig | None = None):
        self.cfg = cfg or ClaimsConfig.load()

    def load(self) -> pd.DataFrame:
        return load_claims(self.cfg.max_month)

    def split(self, df: pd.DataFrame) -> Splits:
        def months(lo_hi: tuple[int, int]) -> pd.DataFrame:
            lo, hi = lo_hi
            return df[df["month_index"].between(lo, hi)].reset_index(drop=True)

        c = self.cfg
        return Splits(months(c.train_months), months(c.valid_months), months(c.test_months))

    def train(self, train: pd.DataFrame, history: pd.DataFrame) -> HistGradientBoostingClassifier:
        model = HistGradientBoostingClassifier(
            categorical_features="from_dtype",
            max_iter=self.cfg.model.max_iter,
            learning_rate=self.cfg.model.learning_rate,
            random_state=self.cfg.seed,
        )
        model.fit(self.training_features(train, history), train[LABEL].astype(int))
        return model

    def training_features(self, rows: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
        """The feature table used for training and for batch scoring."""
        return build_features(rows, history)

    def serving_features(self, result: PipelineResult, rows: pd.DataFrame) -> pd.DataFrame:
        """The features the typed serving path computes for the same rows."""
        from quietbreaks.pipelines.claims.serve import Claim, Scorer

        scorer = Scorer(result.model, result.threshold, result.extra["history"])
        return scorer.features([Claim.from_row(r) for r in rows.to_dict("records")])

    def cost_of_decisions(self, review: np.ndarray, df: pd.DataFrame) -> np.ndarray:
        return cost_of_decisions(review, df, self.cfg.review_cost_inr)

    def subgroup_metric(self, review: np.ndarray, df: pd.DataFrame) -> float:
        """Served auto-approval rate of hi-en claims over that of en claims."""
        return automation_ratio(review, df)

    def choose_threshold(self, p: np.ndarray, valid: pd.DataFrame) -> float:
        costs = [self.cost_of_decisions(p >= t, valid).sum() for t in GRID]
        return float(GRID[int(np.argmin(costs))])

    def run(self) -> PipelineResult:
        df = self.load()
        history = history_of(df)
        splits = self.split(df)
        model = self.train(splits.train, history)
        p_valid = model.predict_proba(self.training_features(splits.valid, history))[:, 1]
        threshold = self.choose_threshold(p_valid, splits.valid)
        p_test = model.predict_proba(self.training_features(splits.test, history))[:, 1]

        test = splits.test
        n = len(test)
        review = p_test >= threshold
        y = test[LABEL].to_numpy().astype(bool)
        metrics = {
            "n_test": float(n),
            "auc": float(roc_auc_score(y, p_test)),
            "threshold": threshold,
            "automation_rate": float(1 - review.mean()),
            "bad_claims_paid": float((~review & y).sum()),
            "cost_per_claim_inr": float(self.cost_of_decisions(review, test).sum() / n),
            "cost_per_claim_approve_all_inr": float(
                self.cost_of_decisions(np.zeros(n), test).sum() / n
            ),
            "cost_per_claim_review_all_inr": float(self.cfg.review_cost_inr),
            "automation_ratio_hi_en_vs_en": automation_ratio(review, test),
        }
        result = PipelineResult(model, threshold, p_test, metrics, fingerprint(p_test), splits)
        result.extra["history"] = history
        result.extra["valid_review_rate"] = float((p_valid >= threshold).mean())
        return result

    def serve_decisions(self, result: PipelineResult, rows: pd.DataFrame) -> np.ndarray:
        """Send every row through the typed serving API. 1 = review, 0 = auto-approve."""
        from quietbreaks.pipelines.claims.serve import Claim, Scorer

        scorer = Scorer(result.model, result.threshold, result.extra["history"])
        claims = [Claim.from_row(r) for r in rows.to_dict("records")]
        return np.array([d.decision == "review" for d in scorer.predict_many(claims)], int)
