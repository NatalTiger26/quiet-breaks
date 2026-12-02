"""Load stage for the credit default testbed.

Default of Credit Card Clients (Yeh and Lien 2009, UCI), OpenML id 42477 v1.
The file is fetched with `dvc import-url` into data/credit_default/ and never
committed. Column meanings come from the OpenML description: x1 is the credit
limit in NT$, x2 to x5 are sex, education, marriage and age, x6 to x11 are the
repayment status from September back to April 2005, x12 to x17 the bill
amounts and x18 to x23 the payments for the same months. y is 1 when the
client defaulted the next month.
"""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from quietbreaks.pipelines.base import find_root

RELPATH = Path("credit_default") / "dataset_42477.pq"
MONTHS = ("sep", "aug", "jul", "jun", "may", "apr")

RENAME = {
    "id": "client_id",
    "x1": "limit_ntd",
    "x2": "sex",
    "x3": "education",
    "x4": "marriage",
    "x5": "age",
    **{f"x{6 + i}": f"pay_status_{m}" for i, m in enumerate(MONTHS)},
    **{f"x{12 + i}": f"bill_ntd_{m}" for i, m in enumerate(MONTHS)},
    **{f"x{18 + i}": f"paid_ntd_{m}" for i, m in enumerate(MONTHS)},
    "y": "defaulted",
}


class DataMissing(FileNotFoundError):
    pass


def data_dir() -> Path:
    """$QB_DATA_DIR if set (patched copies get it from the harness), else the repo's data/."""
    value = os.environ.get("QB_DATA_DIR")
    return Path(value) if value else find_root() / "data"


def data_path() -> Path:
    path = data_dir() / RELPATH
    if not path.exists():
        raise DataMissing(
            f"{path} not found. Fetch it with: uv run dvc update data/credit_default/"
            "dataset_42477.pq.dvc"
        )
    return path


def available() -> bool:
    try:
        data_path()
    except DataMissing:
        return False
    return True


def load() -> pd.DataFrame:
    """All 30,000 clients with readable column names, sorted by client_id."""
    df = pd.read_parquet(data_path()).rename(columns=RENAME)
    df["client_id"] = df["client_id"].astype(int)
    df["defaulted"] = df["defaulted"].astype(str).astype(int)
    for col in ("sex", "education", "marriage", "age"):
        df[col] = df[col].astype(int)
    for m in MONTHS:
        df[f"pay_status_{m}"] = df[f"pay_status_{m}"].astype(int)
    return df.sort_values("client_id").reset_index(drop=True)
