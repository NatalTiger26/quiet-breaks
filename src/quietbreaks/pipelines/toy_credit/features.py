"""Features stage. One function, used by both training and serving."""

from __future__ import annotations

import numpy as np
import pandas as pd

from quietbreaks.pipelines.toy_credit.data import EMPLOYMENT_TYPES

FEATURE_COLUMNS = [
    "log_income",
    "loan_to_income",
    "credit_score",
    "existing_loans",
    "tenure_months",
    "age",
    "city_tier",
    *[f"emp_{e}" for e in EMPLOYMENT_TYPES],
]


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Map raw applicant columns to the model's feature matrix.

    `df` must hold monthly income in `monthly_income_inr`.
    """
    out = pd.DataFrame(index=df.index)
    out["log_income"] = np.log(df["monthly_income_inr"].astype(float))
    out["loan_to_income"] = df["loan_amount_inr"] / (df["monthly_income_inr"] * 12)
    out["credit_score"] = df["credit_score"].astype(float)
    out["existing_loans"] = df["existing_loans"].astype(float)
    out["tenure_months"] = df["tenure_months"].astype(float)
    out["age"] = df["age"].astype(float)
    out["city_tier"] = df["city_tier"].astype(float)
    for e in EMPLOYMENT_TYPES:
        out[f"emp_{e}"] = (df["employment_type"] == e).astype(float)
    return out[FEATURE_COLUMNS]
