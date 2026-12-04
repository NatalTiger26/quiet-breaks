"""Every testbed the harness knows about, by name."""

from __future__ import annotations

from typing import Any

TESTBEDS: dict[str, dict[str, str]] = {
    "toy_credit": {
        "module": "quietbreaks.pipelines.toy_credit.pipeline",
        "cls": "ToyCredit",
        "tests": "tests/pipelines/toy_credit",
    },
    "claims": {
        "module": "quietbreaks.pipelines.claims.pipeline",
        "cls": "Claims",
        "tests": "tests/pipelines/claims",
    },
}


def get_testbed(name: str) -> Any:
    """Return a fresh testbed instance."""
    import importlib

    spec = TESTBEDS[name]
    return getattr(importlib.import_module(spec["module"]), spec["cls"])()


def tests_path(name: str) -> str:
    return TESTBEDS[name]["tests"]
