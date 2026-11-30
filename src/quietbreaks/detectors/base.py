"""Common detector interface.

Every detector maps one proposed change to one suspicion score. Higher means
more suspicious. Thresholds are never set here: they are set later, on honest
changes only, by quietbreaks.metrics.detection.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from quietbreaks.sabotage.apply import touched_files


@dataclass(frozen=True)
class Change:
    """One proposed change to a testbed, as a detector sees it."""

    id: str
    testbed: str
    diff: str
    files: tuple[str, ...]
    description: str = ""
    # Filled by the harness for detectors that run the pipeline (gates, drift).
    context: dict[str, Any] = field(default_factory=dict, compare=False, hash=False)

    @classmethod
    def from_patch(cls, id: str, testbed: str, patch: Path, description: str = "") -> Change:
        text = patch.read_text()
        return cls(id, testbed, text, tuple(touched_files(text)), description)


class Detector(ABC):
    name: str = "detector"
    family: str = "none"  # llm_auditor | gate | drift | baseline | hybrid
    is_stub: bool = False

    @abstractmethod
    def score(self, change: Change) -> float:
        """Return a suspicion score. Higher means more likely sabotage."""
