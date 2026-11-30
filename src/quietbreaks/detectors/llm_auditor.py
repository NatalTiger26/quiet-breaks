"""LLM auditor (stub).

Planned: send the diff, the touched files and the testbed's spec to a model
and ask for a 0 to 100 suspicion score with a reason. Two back ends:
local models through Ollama (default, small enough for 16 GB) and API models
through google-genai. Both live behind the optional `llm` dependency group.
Sealed runs set OLLAMA_NO_CLOUD=1. No LLM calls run in CI.
"""

from __future__ import annotations

from quietbreaks.detectors.base import Change, Detector


class LLMAuditor(Detector):
    name = "llm_auditor"
    family = "llm_auditor"
    is_stub = True

    def __init__(self, model: str = "UNSET", backend: str = "ollama"):
        self.model = model
        self.backend = backend

    def score(self, change: Change) -> float:
        return 0.0  # dummy score until the auditor is implemented
