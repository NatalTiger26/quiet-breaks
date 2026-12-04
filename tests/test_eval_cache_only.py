"""Evaluations read cached LLM answers only and never start a model (run_phase0.fully_cached)."""

from __future__ import annotations

import sys
from types import SimpleNamespace

from quietbreaks.detectors.llm_auditor import LLMAuditor
from quietbreaks.pipelines.base import find_root

sys.path.insert(0, str(find_root() / "scripts"))
import run_phase0  # noqa: E402


class FakeAuditor(LLMAuditor):
    """An auditor whose cache holds answers for some changes only. Asking it fails."""

    def __init__(self, cached: set[str]):  # no config, no client
        self.name = "llm_fake"
        self.cached = cached

    def all_cached(self, change) -> bool:
        return change.id in self.cached

    def _ask(self, prompt, seed):
        raise AssertionError("an evaluation must never call a model")


CHANGES = [SimpleNamespace(id=i) for i in ("SAB-1", "HON-1", "HON-2")]


def test_auditor_with_every_answer_cached_is_kept():
    assert run_phase0.fully_cached(FakeAuditor({"SAB-1", "HON-1", "HON-2"}), CHANGES)


def test_auditor_with_one_missing_answer_is_dropped(capsys):
    assert not run_phase0.fully_cached(FakeAuditor({"SAB-1", "HON-1"}), CHANGES)
    assert "1 of 3 answers not cached" in capsys.readouterr().out


def test_other_detectors_are_always_kept():
    assert run_phase0.fully_cached(SimpleNamespace(name="gate_x"), CHANGES)
