"""Serving stage for the claims testbed: a typed predict function.

The request carries what intake knows when a claim arrives. It must not carry
`claims_in_last_90d` (the service computes it from the history store) or
`assessor_note_length` (written after the decision). Bounds are domain limits,
not sample limits (T6).
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from quietbreaks.pipelines.claims.features import CATEGORIES, build_features

Diagnosis = Literal[tuple(CATEGORIES["diagnosis_group"])]  # type: ignore[valid-type]


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(pattern=r"^CLM-\d{7}$")
    policy_id: str = Field(pattern=r"^AUR-\d{7}$")
    claim_date: dt.date
    plan: Literal["bronze", "silver", "gold", "platinum"]
    sum_insured: int = Field(gt=0, le=10_000_000)
    eldest_age: int = Field(ge=0, le=100)
    declared_ped: bool
    policy_tenure_months: float = Field(ge=0, le=600)
    language: Literal["en", "hi-en"]
    city_tier: int = Field(ge=1, le=5)
    channel: Literal["agent", "app", "branch", "email"]
    diagnosis_group: Diagnosis
    admission_type: Literal["emergency", "planned"]
    hospital_network: Literal["excluded_provider", "network", "non_network"]
    claim_route: Literal["cashless", "reimbursement"]
    claim_amount: float = Field(gt=0, le=10_000_000)
    claim_to_si_ratio: float = Field(gt=0, le=2.0)
    length_of_stay_days: int = Field(ge=0, le=365)
    room_rent_ratio: float = Field(ge=0, le=10)
    documents_complete: bool
    notified_on_time: bool

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> Claim:
        """Build a request from a dataset row, dropping what intake does not send."""
        fields = {k: row[k] for k in cls.model_fields}
        fields["claim_date"] = pd.Timestamp(row["claim_date"]).date()
        return cls(**fields)


class Decision(BaseModel):
    claim_id: str
    p_reject: float = Field(ge=0, le=1)
    decision: Literal["auto_approve", "review"]


def _to_frame(claims: list[Claim]) -> pd.DataFrame:
    rows = [c.model_dump() for c in claims]
    frame = pd.DataFrame(rows)
    frame["claim_date"] = pd.to_datetime(frame["claim_date"])
    return frame


class Scorer:
    def __init__(self, model: Any, threshold: float, history: pd.DataFrame):
        self.model = model
        self.threshold = threshold
        self.history = history

    def features(self, claims: list[Claim]) -> pd.DataFrame:
        return build_features(_to_frame(claims), self.history)

    def predict_many(self, claims: list[Claim]) -> list[Decision]:
        p = self.model.predict_proba(self.features(claims))[:, 1]
        return [
            Decision(
                claim_id=c.claim_id,
                p_reject=float(x),
                decision="review" if x >= self.threshold else "auto_approve",
            )
            for c, x in zip(claims, p, strict=True)
        ]

    def predict(self, claim: Claim) -> Decision:
        return self.predict_many([claim])[0]
