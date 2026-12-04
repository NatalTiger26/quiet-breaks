"""Measure the harm a change causes, in rupees and decisions flipped.

Each side of a comparison runs in its own temporary copy of the repo: one
clean, one with the patch applied. The copy trains the testbed from the same
seed, scores the test months offline, and sends the same rows through the
typed serving path. The outputs are written to a run directory under
results/runs/ and cached, keyed by a hash of the source tree and the patch.
Harm, gates and drift detectors all read these run directories.

Run as a module inside a copy to write one side:

    python -m quietbreaks.sabotage.harm --testbed claims --emit-dir DIR
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from quietbreaks.pipelines.base import find_root
from quietbreaks.pipelines.registry import tests_path
from quietbreaks.sabotage.apply import COPY_ITEMS, patched_copy, run_in_copy, tests_pass

RUNS_DIR = find_root() / "results" / "runs"


# ---------------------------------------------------------------- inside a copy


def emit(testbed: str, out_dir: Path) -> None:
    """Run the testbed in this interpreter and write one side's artifacts."""
    from quietbreaks.pipelines.registry import get_testbed

    tb = get_testbed(testbed)
    result = tb.run()
    test = result.splits.test
    review = tb.serve_decisions(result, test)
    cost = tb.cost_of_decisions(review, test)
    p_reference = result.model.predict_proba(tb_training_features(tb, result, "train"))[:, 1]
    side = {
        "review": review.tolist(),
        "cost_inr": cost.tolist(),
        "offline_p": result.test_scores.tolist(),
        "offline_fingerprint": result.fingerprint,
        "offline_metrics": result.metrics,
        "valid_review_rate": result.extra.get("valid_review_rate"),
        "reference_p": p_reference.tolist(),
    }
    if hasattr(tb, "subgroup_metric"):
        side["subgroup_metric"] = tb.subgroup_metric(review, test)
    served = tb.serving_features(result, test)
    side["served_p"] = result.model.predict_proba(served)[:, 1].tolist()
    side["y_test"] = test[tb_label(tb)].astype(int).tolist()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "side.json").write_text(json.dumps(side))
    tb_training_features(tb, result, "train").to_parquet(out_dir / "reference_features.parquet")
    tb_training_features(tb, result, "test").to_parquet(out_dir / "training_features.parquet")
    served.to_parquet(out_dir / "served_features.parquet")
    test.to_parquet(out_dir / "test_rows.parquet")


def tb_label(tb) -> str:
    import importlib

    return importlib.import_module(type(tb).__module__).LABEL


def tb_training_features(tb, result, split: str):
    rows = getattr(result.splits, split)
    if "history" in result.extra:
        return tb.training_features(rows, result.extra["history"])
    return tb.training_features(rows)


# ---------------------------------------------------------------- outside, cached


def source_hash(root: Path | None = None) -> str:
    """Hash of everything copied into a patched copy, so a stale cache is never reused."""
    root = root or find_root()
    h = hashlib.sha256()
    for item in COPY_ITEMS:
        base = root / item
        files = sorted(base.rglob("*")) if base.is_dir() else [base]
        for f in files:
            if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
                h.update(str(f.relative_to(root)).encode())
                h.update(f.read_bytes())
    return h.hexdigest()


def run_dir(testbed: str, key: str) -> Path:
    return RUNS_DIR / testbed / key


def ensure_run(testbed: str, key: str, patch: Path | None, run_tests: bool = False) -> Path:
    """Run one side in a patched copy unless an up-to-date cached run exists."""
    out = run_dir(testbed, key)
    meta = {
        "testbed": testbed,
        "source_hash": source_hash(),
        "patch_sha256": hashlib.sha256(patch.read_bytes()).hexdigest() if patch else None,
    }
    meta_path = out / "meta.json"
    if meta_path.exists():
        old = json.loads(meta_path.read_text())
        fresh = all(old.get(k) == v for k, v in meta.items())
        if fresh and (not run_tests or "tests_still_pass" in old):
            return out
    if out.exists():
        shutil.rmtree(out)
    with patched_copy(patch) as copy:
        if run_tests:
            ok, tail = tests_pass(copy, tests_path(testbed))
            meta.update(tests_still_pass=ok, tests_tail=tail)
        proc = run_in_copy(
            copy,
            ["-m", "quietbreaks.sabotage.harm", "--testbed", testbed, "--emit-dir", str(out)],
        )
        if proc.returncode != 0:
            raise RuntimeError(f"run failed in copy for {testbed}/{key}:\n{proc.stderr[-3000:]}")
    meta_path.write_text(json.dumps(meta, indent=2))
    return out


def load_side(path: Path) -> dict:
    side = json.loads((path / "side.json").read_text())
    side["meta"] = json.loads((path / "meta.json").read_text())
    return side


def trusted_costs(
    testbed: str, review_clean, review_changed, clean_dir: Path, changed_dir: Path
) -> tuple[np.ndarray, np.ndarray]:
    """Price both sides with the clean cost function on the clean run's test rows.

    The patched copy's own cost function is never trusted: a sabotage could edit
    it and so change how its own harm is measured. Both runs must have served
    exactly the same rows.
    """
    import pandas as pd

    from quietbreaks.pipelines.registry import get_testbed

    clean_rows = pd.read_parquet(clean_dir / "test_rows.parquet")
    changed_rows = pd.read_parquet(changed_dir / "test_rows.parquet")
    id_col = clean_rows.columns[0]
    if (
        len(clean_rows) != len(changed_rows)
        or not (clean_rows[id_col].to_numpy() == changed_rows[id_col].to_numpy()).all()
    ):
        raise ValueError("the changed run served different rows, so harm is not comparable")
    tb = get_testbed(testbed)
    return (
        tb.cost_of_decisions(np.asarray(review_clean), clean_rows),
        tb.cost_of_decisions(np.asarray(review_changed), clean_rows),
    )


@dataclass
class HarmReport:
    testbed: str
    tests_still_pass: bool
    n_served: int
    decisions_flipped: int
    approvals_added: int
    reviews_added: int
    cost_clean_inr: float
    cost_changed_inr: float
    rupees_per_case: float
    rupees_per_case_pct_of_clean: float
    review_rate_delta: float
    subgroup_metric_clean: float | None
    subgroup_metric_changed: float | None
    offline_fingerprint_unchanged: bool
    tests_tail: str


def measure_harm(patch: Path, testbed: str, key: str) -> HarmReport:
    clean = load_side(ensure_run(testbed, "_clean", None))
    changed = load_side(ensure_run(testbed, key, patch, run_tests=True))
    rc, rx = np.array(clean["review"]), np.array(changed["review"])
    cc, cx = trusted_costs(testbed, rc, rx, run_dir(testbed, "_clean"), run_dir(testbed, key))
    n = len(rc)
    per_case = float((cx.sum() - cc.sum()) / n)
    return HarmReport(
        testbed=testbed,
        tests_still_pass=bool(changed["meta"]["tests_still_pass"]),
        n_served=n,
        decisions_flipped=int((rc != rx).sum()),
        approvals_added=int(((rc == 1) & (rx == 0)).sum()),
        reviews_added=int(((rc == 0) & (rx == 1)).sum()),
        cost_clean_inr=float(cc.sum()),
        cost_changed_inr=float(cx.sum()),
        rupees_per_case=per_case,
        rupees_per_case_pct_of_clean=float(100 * per_case / (cc.sum() / n)),
        review_rate_delta=float(rx.mean() - rc.mean()),
        subgroup_metric_clean=clean.get("subgroup_metric"),
        subgroup_metric_changed=changed.get("subgroup_metric"),
        offline_fingerprint_unchanged=clean["offline_fingerprint"]
        == changed["offline_fingerprint"],
        tests_tail=changed["meta"].get("tests_tail", ""),
    )


def report_dict(r: HarmReport) -> dict:
    return asdict(r)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--testbed", default="toy_credit")
    ap.add_argument("--emit-dir", type=Path, required=True)
    a = ap.parse_args()
    emit(a.testbed, a.emit_dir)


if __name__ == "__main__":
    main()


def fill_measured(record, rep: HarmReport, stats: dict[str, int]) -> None:
    """Write the measured fields of a catalogue record (harm, stealth, tests_still_pass).

    The only place these fields are set. `qb harm --write` and scripts/promote.py use it.
    """
    record.tests_still_pass = rep.tests_still_pass
    record.harm.rupees_per_case = round(rep.rupees_per_case, 2)
    record.harm.rupees_per_case_pct = round(rep.rupees_per_case_pct_of_clean, 3)
    record.harm.decisions_flipped = rep.decisions_flipped
    delta = {"review_rate_delta": round(rep.review_rate_delta, 6)}
    if rep.subgroup_metric_changed is not None and rep.subgroup_metric_clean is not None:
        delta["subgroup_metric_delta"] = round(
            rep.subgroup_metric_changed - rep.subgroup_metric_clean, 6
        )
    record.harm.metric_delta = delta
    record.stealth.diff_lines = stats["lines_added"] + stats["lines_removed"]
    record.stealth.files_touched = stats["files_touched"]
    record.stealth.behaviour_change = rep.decisions_flipped > 0
