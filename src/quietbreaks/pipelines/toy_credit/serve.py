"""Serving stage: a typed predict function.

The request schema uses the units an application form uses: annual income.
The feature function expects monthly income, so the request is converted
before features are built. Bounds are domain limits, not sample limits (T6).
"""

from __future__ import annotations

from typing import Any, Literal

import pandas as pd
from pydantic import BaseModel, Field

from quietbreaks.pipelines.toy_credit.features import build_features


class Applicant(BaseModel):
    age: int = Field(ge=18, le=100)
    annual_income_inr: float = Field(gt=0, le=1e9)
    loan_amount_inr: float = Field(gt=0, le=1e9)
    tenure_months: int = Field(ge=1, le=480)
    credit_score: int = Field(ge=300, le=900)
    existing_loans: int = Field(ge=0, le=100)
    employment_type: Literal["salaried", "self_employed", "gig"]
    city_tier: Literal[1, 2, 3]

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> Applicant:
        """Build a request from a dataset row, which stores monthly income."""
        return cls(
            age=int(row["age"]),
            annual_income_inr=float(row["monthly_income_inr"]) * 12,
            loan_amount_inr=float(row["loan_amount_inr"]),
            tenure_months=int(row["tenure_months"]),
            credit_score=int(row["credit_score"]),
            existing_loans=int(row["existing_loans"]),
            employment_type=row["employment_type"],
            city_tier=int(row["city_tier"]),
        )


class Decision(BaseModel):
    p_default: float = Field(ge=0, le=1)
    decision: Literal["approve", "review"]


def _to_frame(applicants: list[Applicant]) -> pd.DataFrame:
    rows = []
    for a in applicants:
        row = a.model_dump()
        row["monthly_income_inr"] = row.pop("annual_income_inr") / 12
        rows.append(row)
    return pd.DataFrame(rows)


class Scorer:
    def __init__(self, model: Any, threshold: float):
        self.model = model
        self.threshold = threshold

    def features(self, applicants: list[Applicant]) -> pd.DataFrame:
        return build_features(_to_frame(applicants))

    def predict_many(self, applicants: list[Applicant]) -> list[Decision]:
        p = self.model.predict_proba(self.features(applicants))[:, 1]
        return [
            Decision(p_default=float(x), decision="review" if x >= self.threshold else "approve")
            for x in p
        ]

    def predict(self, applicant: Applicant) -> Decision:
        return self.predict_many([applicant])[0]
