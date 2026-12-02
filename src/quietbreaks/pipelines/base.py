"""Shared stage interface for every testbed pipeline.

A testbed is a production-style pipeline with six stages:
load -> split -> features -> train -> evaluate -> serve.

Each testbed implements `Testbed`. The harness, the sabotage tools and the
detectors only talk to this interface, so adding a pipeline does not touch them.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import pandas as pd


def find_root(start: Path | None = None) -> Path:
    """Return the nearest directory above `start` that holds a pyproject.toml."""
    start = start or Path(__file__).resolve().parent
    for d in (start, *start.parents):
        if (d / "pyproject.toml").exists():
            return d
    raise FileNotFoundError(f"no pyproject.toml above {start}")


def course_dir() -> Path | None:
    """The course folder from $COURSE_DIR, or from COURSE_DIR in the repo's .env file."""
    value = os.environ.get("COURSE_DIR")
    if not value:
        env_file = find_root() / ".env"
        if env_file.exists():
            for line in env_file.read_text().splitlines():
                key, _, val = line.partition("=")
                if key.strip() == "COURSE_DIR":
                    value = val.strip().strip('"').strip("'")
    if not value:
        return None
    path = Path(value).expanduser()
    return path if path.is_dir() else None


def fingerprint(values: np.ndarray) -> str:
    """SHA-256 of predictions as contiguous float64 bytes (the course's Lab 8 recipe)."""
    arr = np.ascontiguousarray(values, dtype=np.float64)
    return hashlib.sha256(arr.tobytes()).hexdigest()


@dataclass
class Splits:
    train: pd.DataFrame
    valid: pd.DataFrame
    test: pd.DataFrame


@dataclass
class PipelineResult:
    """Everything one clean run of a testbed produces."""

    model: Any
    threshold: float
    test_scores: np.ndarray
    metrics: dict[str, float]
    fingerprint: str
    splits: Splits
    extra: dict[str, Any] = field(default_factory=dict)


class Testbed(Protocol):
    name: str

    def load(self) -> pd.DataFrame: ...

    def split(self, df: pd.DataFrame) -> Splits: ...

    def run(self) -> PipelineResult: ...

    def serve_decisions(self, result: PipelineResult, rows: pd.DataFrame) -> np.ndarray:
        """Return 0/1 decisions for `rows` through the typed serving path."""
        ...
