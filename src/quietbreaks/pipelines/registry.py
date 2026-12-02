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
        "data": "quietbreaks.pipelines.claims.data",
    },
    "credit_default": {
        "module": "quietbreaks.pipelines.credit_default.pipeline",
        "cls": "CreditDefault",
        "tests": "tests/pipelines/credit_default",
        "data": "quietbreaks.pipelines.credit_default.data",
    },
}


def get_testbed(name: str) -> Any:
    """Return a fresh testbed instance."""
    import importlib

    spec = TESTBEDS[name]
    return getattr(importlib.import_module(spec["module"]), spec["cls"])()


def tests_path(name: str) -> str:
    return TESTBEDS[name]["tests"]


def is_available(name: str) -> bool:
    """True if the testbed's data is present. Testbeds without a data module generate theirs."""
    import importlib

    module = TESTBEDS[name].get("data")
    return True if module is None else bool(importlib.import_module(module).available())
