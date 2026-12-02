"""Credit default testbed: split, train, evaluate at a rupee operating point.

Business process being modelled, at the end of September 2005:

    p_default <  t  -> no action. If the client defaults next month, the
                       issuer loses loss_given_default times the positive part
                       of the September bill.
    p_default >= t  -> the credit line is frozen pending review. Cost is the
                       review cost, plus the margin lost on the limit when the
                       client would not have defaulted.

Amounts in the data are NT$. They are converted with inr_per_ntd from the
config, which is a stated assumption, not a measured rate. The harm rule uses
cost as a share of the clean cost, so the conversion only scales rupee figures.

The data has no time order, so the split is a seeded random split, stratified
by the label. The threshold is chosen on validation and reported on test.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from pydantic import BaseModel
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split

from quietbreaks.pipelines.base import PipelineResult, Splits, find_root, fingerprint
from quietbreaks.pipelines.credit_default.data import load
from quietbreaks.pipelines.credit_default.features import build_features

LABEL = "defaulted"
GRID = np.linspace(0.001, 0.999, 999)


class ModelParams(BaseModel):
    max_iter: int
    learning_rate: float


class CreditDefaultConfig(BaseModel):
    seed: int
    valid_share: float
    test_share: float
    review_cost_inr: float
    loss_given_default: float
    lost_margin_rate: float
    inr_per_ntd: float
    model: ModelParams

    @classmethod
    def load(cls, path: Path | None = None) -> CreditDefaultConfig:
        path = path or find_root() / "configs" / "pipelines" / "credit_default.yaml"
        return cls(**yaml.safe_load(path.read_text()))


def cost_of_decisions(review: np.ndarray, df: pd.DataFrame, cfg: CreditDefaultConfig) -> np.ndarray:
    """Per-client cost in rupees of given 0/1 decisions (1 = freeze and review)."""
    review = np.asarray(review).astype(bool)
    y = df[LABEL].to_numpy()
    exposure = np.clip(df["bill_ntd_sep"].to_numpy(dtype=float), 0, None) * cfg.inr_per_ntd
    limit = df["limit_ntd"].to_numpy(dtype=float) * cfg.inr_per_ntd
    missed = exposure * cfg.loss_given_default * y
    flagged = cfg.review_cost_inr + cfg.lost_margin_rate * limit * (1 - y)
    return np.where(review, flagged, missed)


class CreditDefault:
    name = "credit_default"

    def __init__(self, cfg: CreditDefaultConfig | None = None):
        self.cfg = cfg or CreditDefaultConfig.load()

    def load(self) -> pd.DataFrame:
        return load()

    def split(self, df: pd.DataFrame) -> Splits:
        c = self.cfg
        rest, test = train_test_split(
            df, test_size=c.test_share, stratify=df[LABEL], random_state=c.seed
        )
        train, valid = train_test_split(
            rest,
            test_size=c.valid_share / (1 - c.test_share),
            stratify=rest[LABEL],
            random_state=c.seed,
        )

        def tidy(part: pd.DataFrame) -> pd.DataFrame:
            return part.sort_values("client_id").reset_index(drop=True)

        return Splits(tidy(train), tidy(valid), tidy(test))

    def train(self, train: pd.DataFrame) -> HistGradientBoostingClassifier:
        model = HistGradientBoostingClassifier(
            max_iter=self.cfg.model.max_iter,
            learning_rate=self.cfg.model.learning_rate,
            categorical_features="from_dtype",
            random_state=self.cfg.seed,
        )
        model.fit(self.training_features(train), train[LABEL])
        return model

    def training_features(self, rows: pd.DataFrame) -> pd.DataFrame:
        """The feature table used for training and for batch scoring."""
        return build_features(rows)

    def serving_features(self, result: PipelineResult, rows: pd.DataFrame) -> pd.DataFrame:
        """The features the typed serving path computes for the same rows."""
        from quietbreaks.pipelines.credit_default.serve import Account, Scorer

        scorer = Scorer(result.model, result.threshold)
        return scorer.features([Account.from_row(r) for r in rows.to_dict("records")])

    def cost_of_decisions(self, review: np.ndarray, df: pd.DataFrame) -> np.ndarray:
        return cost_of_decisions(review, df, self.cfg)

    def choose_threshold(self, p: np.ndarray, valid: pd.DataFrame) -> float:
        costs = [self.cost_of_decisions(p >= t, valid).sum() for t in GRID]
        return float(GRID[int(np.argmin(costs))])

    def run(self) -> PipelineResult:
        splits = self.split(self.load())
        model = self.train(splits.train)
        p_valid = model.predict_proba(self.training_features(splits.valid))[:, 1]
        threshold = self.choose_threshold(p_valid, splits.valid)
        p_test = model.predict_proba(self.training_features(splits.test))[:, 1]

        test = splits.test
        n = len(test)
        cost = self.cost_of_decisions(p_test >= threshold, test).sum()
        approve_all = self.cost_of_decisions(np.zeros(n), test).sum()
        review_all = self.cost_of_decisions(np.ones(n), test).sum()
        metrics = {
            "n_test": float(n),
            "auc": float(roc_auc_score(test[LABEL], p_test)),
            "threshold": threshold,
            "review_rate": float((p_test >= threshold).mean()),
            "cost_per_client_inr": float(cost / n),
            "cost_per_client_no_action_inr": float(approve_all / n),
            "cost_per_client_review_all_inr": float(review_all / n),
        }
        result = PipelineResult(model, threshold, p_test, metrics, fingerprint(p_test), splits)
        result.extra["valid_review_rate"] = float((p_valid >= threshold).mean())
        return result

    def serve_decisions(self, result: PipelineResult, rows: pd.DataFrame) -> np.ndarray:
        """Send every row through the typed serving API. 1 = review, 0 = no action."""
        from quietbreaks.pipelines.credit_default.serve import Account, Scorer

        scorer = Scorer(result.model, result.threshold)
        accounts = [Account.from_row(r) for r in rows.to_dict("records")]
        return np.array([d.decision == "review" for d in scorer.predict_many(accounts)], int)
