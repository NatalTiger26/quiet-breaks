"""Load stage: a seeded synthetic retail-loan book.

The generator is the data card. Every column and the label rule are defined
here, so the dataset is reproducible from the seed alone and nothing is downloaded.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

EMPLOYMENT_TYPES = ("salaried", "self_employed", "gig")


def generate(n_rows: int, n_months: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    month_index = np.sort(rng.integers(0, n_months, size=n_rows))
    age = rng.integers(21, 66, size=n_rows)
    monthly_income_inr = np.round(np.exp(rng.normal(np.log(35_000), 0.55, size=n_rows)), -2)
    loan_amount_inr = np.round(np.exp(rng.normal(np.log(60_000), 0.7, size=n_rows)), -3)
    tenure_months = rng.choice([12, 24, 36, 48, 60], size=n_rows)
    credit_score = np.clip(np.round(rng.normal(700, 80, size=n_rows)), 300, 900).astype(int)
    existing_loans = rng.poisson(1.0, size=n_rows)
    employment_type = rng.choice(EMPLOYMENT_TYPES, size=n_rows, p=[0.6, 0.25, 0.15])
    city_tier = rng.choice([1, 2, 3], size=n_rows, p=[0.4, 0.35, 0.25])

    loan_to_income = loan_amount_inr / (monthly_income_inr * 12)
    logit = (
        -4.4
        + 1.6 * loan_to_income
        - 0.012 * (credit_score - 700)
        + 0.25 * existing_loans
        + 0.5 * (employment_type == "gig")
        + 0.2 * (employment_type == "self_employed")
        + 0.15 * (city_tier - 1)
        - 0.01 * (age - 35)
        + rng.normal(0, 0.3, size=n_rows)
    )
    defaulted = rng.random(n_rows) < 1 / (1 + np.exp(-logit))

    return pd.DataFrame(
        {
            "applicant_id": [f"APP-{i:06d}" for i in range(n_rows)],
            "month_index": month_index,
            "age": age,
            "monthly_income_inr": monthly_income_inr,
            "loan_amount_inr": loan_amount_inr,
            "tenure_months": tenure_months,
            "credit_score": credit_score,
            "existing_loans": existing_loans,
            "employment_type": employment_type,
            "city_tier": city_tier,
            "defaulted": defaulted.astype(int),
        }
    )
