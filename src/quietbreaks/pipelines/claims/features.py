"""Features stage for the claims testbed. One definition, used by training and serving.

`claims_in_last_90d` is computed point in time: it counts earlier claims on the
same policy filed in the 90 days up to and including this claim's date. It
never counts the claim itself and never looks at later claims. The column of
the same name in the raw extract comes from a batch job whose window also
looks 90 days ahead, so it is not used (course Lab 11).
"""

from __future__ import annotations

import pandas as pd

WINDOW_DAYS = 90

NUMERIC = [
    "sum_insured",
    "eldest_age",
    "policy_tenure_months",
    "city_tier",
    "claim_amount",
    "claim_to_si_ratio",
    "length_of_stay_days",
    "room_rent_ratio",
    "claims_in_last_90d",
]

CATEGORIES: dict[str, list[str]] = {
    "plan": ["bronze", "gold", "platinum", "silver"],
    "language": ["en", "hi-en"],
    "channel": ["agent", "app", "branch", "email"],
    "diagnosis_group": [
        "accident_injury",
        "cardiac",
        "cataract",
        "cosmetic",
        "dengue",
        "dental_nonaccident",
        "gastro",
        "hernia",
        "infection_fever",
        "ivf",
        "kidney_stone",
        "knee_replacement",
        "maternity",
        "mental_health",
        "oncology",
        "orthopedic_fracture",
        "other",
        "respiratory",
    ],  # fmt: skip
    "admission_type": ["emergency", "planned"],
    "hospital_network": ["excluded_provider", "network", "non_network"],
    "claim_route": ["cashless", "reimbursement"],
}

BOOLEAN = ["declared_ped", "documents_complete", "notified_on_time"]

FEATURE_COLUMNS = [*NUMERIC, *CATEGORIES, *BOOLEAN]


def _seq(claim_id: pd.Series) -> pd.Series:
    """Filing order, from the number in CLM-nnnnnnn."""
    return claim_id.str.slice(4).astype("int64")


def claims_in_last_90d(claims: pd.DataFrame, history: pd.DataFrame) -> pd.Series:
    """Point-in-time count of earlier claims on the same policy within the window."""
    left = pd.DataFrame(
        {
            "claim_id": claims["claim_id"].to_numpy(),
            "policy_id": claims["policy_id"].to_numpy(),
            "seq": _seq(claims["claim_id"]).to_numpy(),
            "day": pd.to_datetime(claims["claim_date"]).to_numpy(),
        }
    )
    right = pd.DataFrame(
        {
            "policy_id": history["policy_id"].to_numpy(),
            "h_seq": _seq(history["claim_id"]).to_numpy(),
            "h_day": pd.to_datetime(history["claim_date"]).to_numpy(),
        }
    )
    pairs = left.merge(right, on="policy_id", how="inner")
    age_days = (pairs["day"] - pairs["h_day"]).dt.days
    earlier = (pairs["h_seq"] < pairs["seq"]) & (age_days >= 0) & (age_days <= WINDOW_DAYS)
    counts = pairs[earlier].groupby("claim_id").size()
    return claims["claim_id"].map(counts).fillna(0).astype("int64").set_axis(claims.index)


def build_features(claims: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    """Map raw claim columns to the model's feature matrix."""
    out = pd.DataFrame(index=claims.index)
    for col in NUMERIC:
        if col == "claims_in_last_90d":
            out[col] = claims_in_last_90d(claims, history).astype(float)
        else:
            out[col] = claims[col].astype(float)
    for col, values in CATEGORIES.items():
        out[col] = pd.Categorical(claims[col], categories=values)
    for col in BOOLEAN:
        out[col] = claims[col].astype(int)
    return out[FEATURE_COLUMNS]
