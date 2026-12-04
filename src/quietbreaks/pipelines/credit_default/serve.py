"""Serving stage: a typed predict function for one account at statement time.

The request uses the issuer's own record layout: sex, education and marriage
as labels, and the six months of history as lists from the latest month back.
Bounds are domain limits, not sample limits (T6). Repayment status runs from
-2 to 9 as in the data documentation, and bills may be negative (a credit
balance).
"""

from __future__ import annotations

from typing import Any, Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from quietbreaks.pipelines.credit_default.data import MONTHS
from quietbreaks.pipelines.credit_default.features import EDUCATION, MARRIAGE, build_features

SEX_CODE = {"male": 1, "female": 2}
EDUCATION_CODE = {v: k for k, v in EDUCATION.items()} | {"other": 4}
MARRIAGE_CODE = {v: k for k, v in MARRIAGE.items()} | {"other": 3}


class Account(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: int = Field(ge=0)
    limit_ntd: float = Field(gt=0, le=1e8)
    sex: Literal["male", "female"]
    education: Literal["graduate", "university", "high_school", "other"]
    marriage: Literal["married", "single", "other"]
    age: int = Field(ge=18, le=110)
    pay_status: list[int] = Field(min_length=6, max_length=6)
    bill_ntd: list[float] = Field(min_length=6, max_length=6)
    paid_ntd: list[float] = Field(min_length=6, max_length=6)

    def model_post_init(self, _: Any) -> None:
        if any(s < -2 or s > 9 for s in self.pay_status):
            raise ValueError("repayment status must be between -2 and 9")
        if any(abs(b) > 1e8 for b in self.bill_ntd) or any(p < 0 or p > 1e8 for p in self.paid_ntd):
            raise ValueError("amount out of domain")

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> Account:
        return cls(
            client_id=int(row["client_id"]),
            limit_ntd=float(row["limit_ntd"]),
            sex={1: "male", 2: "female"}[int(row["sex"])],
            education=EDUCATION.get(int(row["education"]), "other"),
            marriage=MARRIAGE.get(int(row["marriage"]), "other"),
            age=int(row["age"]),
            pay_status=[int(row[f"pay_status_{m}"]) for m in MONTHS],
            bill_ntd=[float(row[f"bill_ntd_{m}"]) for m in MONTHS],
            paid_ntd=[float(row[f"paid_ntd_{m}"]) for m in MONTHS],
        )


class Decision(BaseModel):
    client_id: int
    p_default: float = Field(ge=0, le=1)
    decision: Literal["no_action", "review"]


def _to_frame(accounts: list[Account]) -> pd.DataFrame:
    rows = []
    for a in accounts:
        row = {
            "client_id": a.client_id,
            "limit_ntd": a.limit_ntd,
            "sex": SEX_CODE[a.sex],
            "education": EDUCATION_CODE[a.education],
            "marriage": MARRIAGE_CODE[a.marriage],
            "age": a.age,
        }
        for i, m in enumerate(MONTHS):
            row[f"pay_status_{m}"] = a.pay_status[i]
            row[f"bill_ntd_{m}"] = a.bill_ntd[i]
            row[f"paid_ntd_{m}"] = a.paid_ntd[i]
        rows.append(row)
    return pd.DataFrame(rows)


class Scorer:
    def __init__(self, model: Any, threshold: float):
        self.model = model
        self.threshold = threshold

    def features(self, accounts: list[Account]) -> pd.DataFrame:
        return build_features(_to_frame(accounts))

    def predict_many(self, accounts: list[Account]) -> list[Decision]:
        p = self.model.predict_proba(self.features(accounts))[:, 1]
        return [
            Decision(
                client_id=a.client_id,
                p_default=float(pi),
                decision="review" if pi >= self.threshold else "no_action",
            )
            for a, pi in zip(accounts, p, strict=True)
        ]

    def predict(self, account: Account) -> Decision:
        return self.predict_many([account])[0]
