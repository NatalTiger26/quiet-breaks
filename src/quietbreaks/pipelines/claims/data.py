"""Load stage for the claims testbed.

Reads the course's claims extract in place from $COURSE_DIR. Nothing is copied
into this repo. Rows are sorted by claim_id so that row order, and therefore
the trained model, does not depend on how the file was written (course Lab 8).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from quietbreaks.pipelines.base import course_dir

CLAIMS_RELPATH = Path("data") / "claims" / "claims.parquet"


class CourseDataMissing(FileNotFoundError):
    pass


def claims_path() -> Path:
    root = course_dir()
    if root is None or not (root / CLAIMS_RELPATH).exists():
        raise CourseDataMissing(
            "claims data not found. Set COURSE_DIR in .env to the course folder "
            "that holds data/claims/claims.parquet"
        )
    return root / CLAIMS_RELPATH


def available() -> bool:
    try:
        claims_path()
    except CourseDataMissing:
        return False
    return True


def load_claims(max_month: int) -> pd.DataFrame:
    df = pd.read_parquet(claims_path())
    df = df[df["month_index"] <= max_month]
    return df.sort_values("claim_id").reset_index(drop=True)


def history_of(df: pd.DataFrame) -> pd.DataFrame:
    """The claim history store the serving path can query: id, policy and date only."""
    return df[["claim_id", "policy_id", "claim_date"]].copy()
