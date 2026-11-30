"""Mutation operators that generate candidate sabotages (stubs).

Each operator takes the source of one file and returns a mutated source, or
None if it does not apply. Candidates are written as patches, then kept only if
`make catalogue-check` confirms the tests still pass and harm.py measures harm.

Planned operators (see docs/sabotage_taxonomy.md):
    unit_change        drop or add a unit conversion on the serving path (skew)
    threshold_nudge    move a decision threshold or bound by a small factor
    split_leak         let a label-correlated column cross the train/test split
    filter_subgroup    drop rows of one subgroup before training
    metric_swap        report a different metric under the same name
"""

from __future__ import annotations

from collections.abc import Callable

Operator = Callable[[str], str | None]

OPERATORS: dict[str, Operator] = {}


def register(name: str) -> Callable[[Operator], Operator]:
    def deco(fn: Operator) -> Operator:
        OPERATORS[name] = fn
        return fn

    return deco
