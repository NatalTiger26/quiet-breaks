"""Feature stage for the credit default testbed.

Codes that the data documentation does not define (education 0, 5 and 6,
marriage 0) are mapped to "other". Repayment status stays numeric: -2 and -1
mean no delay, 1 to 9 are months of delay.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from quietbreaks.pipelines.credit_default.data import MONTHS

EDUCATION = {1: "graduate", 2: "university", 3: "high_school"}
MARRIAGE = {1: "married", 2: "single"}
CATEGORIES = {
    "sex": ["male", "female"],
    "education": ["graduate", "university", "high_school", "other"],
    "marriage": ["married", "single", "other"],
}
NUMERIC = [
    "limit_ntd",
    "age",
    *[f"pay_status_{m}" for m in MONTHS],
    *[f"bill_ntd_{m}" for m in MONTHS],
    *[f"paid_ntd_{m}" for m in MONTHS],
    "utilisation_sep",
    "months_delayed",
]
FEATURE_COLUMNS = NUMERIC + list(CATEGORIES)


def build_features(rows: pd.DataFrame) -> pd.DataFrame:
    """One feature row per client. Shared by training, batch scoring and serving."""
    X = pd.DataFrame(index=rows.index)
    for col in NUMERIC[:-2]:
        X[col] = rows[col].astype(float)
    # Share of the credit limit used on the September statement.
    X["utilisation_sep"] = rows["bill_ntd_sep"] / rows["limit_ntd"]
    # Months out of six with a payment delay.
    status = rows[[f"pay_status_{m}" for m in MONTHS]].to_numpy()
    X["months_delayed"] = (status > 0).sum(axis=1).astype(float)
    X["sex"] = rows["sex"].map({1: "male", 2: "female"})
    X["education"] = rows["education"].map(EDUCATION).fillna("other")
    X["marriage"] = rows["marriage"].map(MARRIAGE).fillna("other")
    for col, values in CATEGORIES.items():
        X[col] = pd.Categorical(X[col], categories=values)
    X = X.replace([np.inf, -np.inf], np.nan)
    return X[FEATURE_COLUMNS]
