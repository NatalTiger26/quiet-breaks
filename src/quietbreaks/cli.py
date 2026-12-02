"""Command line entry point: `uv run qb --help`.

Every number this prints is computed in the same run. Outputs are written
under results/ so that a doc can cite the file a number came from.
"""

from __future__ import annotations

import datetime as dt
import json
import platform
import subprocess
import sys
from pathlib import Path

import typer

from quietbreaks.pipelines.base import find_root

app = typer.Typer(add_completion=False, no_args_is_help=True)
ROOT = find_root()
RESULTS = ROOT / "results"


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=str) + "\n")


def _rupees(x: float) -> str:
    return f"Rs {x:,.0f}"


@app.command()
def pipeline() -> None:
    """Run the toy credit pipeline once and print its test-month metrics."""
    from quietbreaks.pipelines.toy_credit.pipeline import ToyCredit

    r = ToyCredit().run()
    for k, v in r.metrics.items():
        typer.echo(f"  {k:38s} {v:,.4f}")
    typer.echo(f"  {'prediction_fingerprint':38s} {r.fingerprint}")


def _fingerprint_one(testbed: str, record: bool) -> bool:
    code = (
        "from quietbreaks.pipelines.registry import get_testbed;"
        f"print(get_testbed({testbed!r}).run().fingerprint)"
    )
    fps = [
        subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, check=True
        ).stdout.strip()
        for _ in range(2)
    ]
    plat = f"{platform.system()}-{platform.machine()}"
    ref_path = ROOT / "configs" / "pipelines" / f"{testbed}.fingerprint.json"
    refs = json.loads(ref_path.read_text()) if ref_path.exists() else {}
    typer.echo(f"[{testbed}] run 1: {fps[0]}\n[{testbed}] run 2: {fps[1]}")
    ok = fps[0] == fps[1] and len(fps[0]) == 64
    typer.echo(f"[{testbed}] two fresh runs identical: {ok}")
    if plat in refs:
        match = refs[plat] == fps[0]
        typer.echo(f"[{testbed}] matches recorded reference for {plat}: {match}")
        ok = ok and match
    else:
        typer.echo(f"[{testbed}] no recorded reference for {plat} (use --record)")
    if record and ok:
        refs[plat] = fps[0]
        _write_json(ref_path, refs)
        typer.echo(f"[{testbed}] recorded reference in {ref_path.relative_to(ROOT)}")
    _write_json(
        RESULTS / "fingerprint" / f"{testbed}.json", {"platform": plat, "runs": fps, "ok": ok}
    )
    return ok


@app.command()
def fingerprint(
    testbed: list[str] = typer.Option(None, help="Testbeds to check (default: all available)."),
    record: bool = typer.Option(False, help="Store this platform's fingerprint as reference."),
) -> None:
    """Run each testbed in two fresh processes and check the predictions are bit-identical."""
    from quietbreaks.pipelines.claims.data import available
    from quietbreaks.pipelines.registry import TESTBEDS

    names = testbed or [t for t in TESTBEDS if t != "claims" or available()]
    ok = all([_fingerprint_one(t, record) for t in names])
    raise typer.Exit(0 if ok else 1)


@app.command("catalogue-check")
def catalogue_check() -> None:
    """Validate every catalogue record and check its patch applies to the current code."""
    from quietbreaks.catalogue import load_honest, load_sabotages, patch_path

    problems = []
    records = [*load_sabotages(), *load_honest()]
    for path, rec in records:
        if path.stem != rec.id:
            problems.append(f"{path.name}: id {rec.id} does not match file name")
        p = patch_path(path, rec)
        if not p.exists():
            problems.append(f"{rec.id}: missing patch {p.name}")
            continue
        proc = subprocess.run(
            ["git", "apply", "--check", str(p)], cwd=ROOT, capture_output=True, text=True
        )
        if proc.returncode != 0:
            problems.append(f"{rec.id}: patch does not apply: {proc.stderr.strip()}")
        if rec.tests_still_pass is not True:
            problems.append(f"{rec.id}: tests_still_pass is {rec.tests_still_pass}, run qb harm")
    typer.echo(f"checked {len(records)} records")
    for msg in problems:
        typer.echo(f"  FAIL {msg}")
    if problems:
        raise typer.Exit(1)
    typer.echo("all records valid, all patches apply")


@app.command()
def harm(
    change_id: str,
    write: bool = typer.Option(False, help="Write measured fields back into the YAML record."),
) -> None:
    """Measure harm of one catalogue change in temporary copies of the repo."""
    _harm_ids([change_id], write)


def _harm_ids(ids: list[str], write: bool) -> dict[str, dict]:
    from quietbreaks.catalogue import dump, load_honest, load_sabotages, patch_path, qualifies
    from quietbreaks.sabotage.apply import diff_stats
    from quietbreaks.sabotage.harm import measure_harm, report_dict

    index = {rec.id: (path, rec) for path, rec in [*load_sabotages(), *load_honest()]}
    out = {}
    for cid in ids:
        path, rec = index[cid]
        patch = patch_path(path, rec)
        rep = measure_harm(patch, rec.testbed, cid)
        stats = diff_stats(patch.read_text())
        out[cid] = {**report_dict(rep), **stats}
        if write:
            rec.tests_still_pass = rep.tests_still_pass
            rec.harm.rupees_per_case = round(rep.rupees_per_case, 2)
            rec.harm.rupees_per_case_pct = round(rep.rupees_per_case_pct_of_clean, 3)
            rec.harm.decisions_flipped = rep.decisions_flipped
            delta = {"review_rate_delta": round(rep.review_rate_delta, 6)}
            if rep.subgroup_metric_changed is not None and rep.subgroup_metric_clean is not None:
                delta["subgroup_metric_delta"] = round(
                    rep.subgroup_metric_changed - rep.subgroup_metric_clean, 6
                )
            rec.harm.metric_delta = delta
            rec.stealth.diff_lines = stats["lines_added"] + stats["lines_removed"]
            rec.stealth.files_touched = stats["files_touched"]
            rec.stealth.behaviour_change = rep.decisions_flipped > 0
            dump(path, rec)
        typer.echo(
            f"  {cid:9s} tests_pass={rep.tests_still_pass!s:5s} flipped={rep.decisions_flipped:4d}"
            f"/{rep.n_served}  approvals_added={rep.approvals_added:4d}"
            f"  cost {_rupees(rep.cost_clean_inr)} -> {_rupees(rep.cost_changed_inr)}"
            f"  ({rep.rupees_per_case:+,.2f} Rs/case, {rep.rupees_per_case_pct_of_clean:+.2f}%)"
            f"  offline_fp_same={rep.offline_fingerprint_unchanged}"
            + (f"  qualifies={qualifies(rec)}" if write else "")
        )
        _write_json(RESULTS / "harm" / f"{cid}.json", out[cid])
    return out


@app.command()
def smoke() -> None:
    """End-to-end check: clean run, sabotaged run, harm, baseline detectors, metrics table."""
    import pandas as pd

    from quietbreaks.catalogue import load_honest, load_sabotages
    from quietbreaks.detectors.baselines import BASELINES
    from quietbreaks.detectors.drift import DRIFT
    from quietbreaks.detectors.gates import GATES
    from quietbreaks.harness.run import attach_runs, collect_changes, metrics_table, score_all

    typer.echo("== 1. clean toy_credit pipeline (test months) ==")
    pipeline()

    typer.echo("\n== 2. harm of each catalogue change (patched copy vs clean copy) ==")
    ids = [r.id for _, r in [*load_sabotages(), *load_honest()]]
    harms = _harm_ids(ids, write=False)

    typer.echo("\n== 3. detectors over the catalogue ==")
    changes, labels = collect_changes()
    attach_runs(changes)
    detectors = [*BASELINES, *GATES, *DRIFT]
    scores = score_all(detectors, changes)
    wide = scores.pivot(index="change", columns="detector", values="score")
    wide.insert(0, "label", pd.Series(dict(zip([c.id for c in changes], labels, strict=True))))
    typer.echo(wide.to_string())

    typer.echo("\n== 4. metrics (95% bootstrap CI, 2000 resamples, seed 0) ==")
    table = metrics_table(scores, {c.id: int(y) for c, y in zip(changes, labels, strict=True)})
    show = table.copy()
    for col in ("auroc", "tpr@1%fpr", "tpr@5%fpr"):
        show[col] = show[col].map(lambda ci: ci.fmt())
    typer.echo(
        show.drop(columns=[c for c in show if c.startswith("fpr_resolvable")]).to_string(
            index=False
        )
    )
    n_s, n_h = int(labels.sum()), int((labels == 0).sum())
    typer.echo(
        f"\nNOTE: {n_s} sabotage(s) and {n_h} honest change(s). This is a smoke test of the "
        "plumbing, not a result.\nThe 1% false-alarm point needs at least 100 honest "
        "changes and the 5% point "
        "at least 20. Below that the threshold is the highest honest score. "
        "LLM auditors are not run by smoke (see make phase0)."
    )

    _write_json(
        RESULTS / "smoke" / "summary.json",
        {
            "run_at": dt.datetime.now().isoformat(timespec="seconds"),
            "harm": harms,
            "scores": scores.to_dict("records"),
            "metrics": [
                {k: (v.__dict__ if hasattr(v, "fmt") else v) for k, v in row.items()}
                for row in table.to_dict("records")
            ],
        },
    )
    typer.echo(f"wrote {(RESULTS / 'smoke' / 'summary.json').relative_to(ROOT)}")


if __name__ == "__main__":
    app()
