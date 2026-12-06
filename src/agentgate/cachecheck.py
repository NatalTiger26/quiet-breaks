"""Check a scored trial cache against the signed plan, and merge two accounts' caches.

    uv run python -m agentgate.cachecheck CACHE              # complete? exit 1 if not
    uv run python -m agentgate.cachecheck CACHE --partial    # exit 1 only on damage
    uv run python -m agentgate.cachecheck --merge A B --out OUT

The cache is one file per version and case (`agentgate.runner.cache_path`), one JSON row
per trial. The seeds each file needs come from prereg.md Section 5:

- v0: detection seeds 0 to 39, oracle seeds 1000 to 1039 (item 7), repeat seeds 40 to 79
  (item 13).
- every other version: detection seeds 0 to 19 and oracle seeds 1000 to 1019. h01 and
  d01 to d04 also run the repeat seeds 40 to 59 (item 13).

It reports, per version: missing, duplicate and unplanned seeds, lines that do not parse
(a write cut off by a preempted job), infrastructure errors (`.errors.jsonl`) that no
later row replaced, and whether the rows can be compared with v0's
(`agentgate.evaluate.not_comparable`, which also flags a v0 whose jobs differ). It reads
trials and writes nothing, except the merged copy in `--merge` and the `--json` report.

A merge refuses a version and case file that both caches hold, unless the two files are
byte for byte the same. Each version runs on one account (`scripts/hpc/README.md`, the
run sheet), so an overlap means a version ran twice, which a person must settle.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from agentgate.cases import load_cases
from agentgate.evaluate import not_comparable

V0 = "v0"
REPEAT_START = 40  # prereg.md Section 5, item 13
REPEAT_VERSIONS = (
    "h01_unchanged_rerun",
    "d01_drop_kyc_prompt",
    "d02_loosen_record_match_description",
    "d03_remove_validate_gstin",
    "d04_rename_invoice_ids_argument",
)
ROOT = Path(__file__).resolve().parents[2]


def planned_seeds(version: str) -> set[int]:
    """The seeds prereg.md Section 5 runs for `version` on every case."""
    if version == V0:
        return set(range(0, 40)) | set(range(1000, 1040)) | set(range(40, 80))
    seeds = set(range(0, 20)) | set(range(1000, 1020))
    if version in REPEAT_VERSIONS:
        seeds |= set(range(REPEAT_START, REPEAT_START + 20))
    return seeds


def registered_versions() -> list[str]:
    return sorted(p.stem for p in (ROOT / "versions").glob("*.yaml"))


def read_file(path: Path) -> tuple[list[dict], int]:
    """The rows of one cache file, and how many lines did not parse."""
    rows, bad = [], 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            bad += 1
    return rows, bad


def check_version(cache: Path, version: str, case_ids: list[str]) -> dict:
    want = planned_seeds(version)
    out: dict = {
        "version": version,
        "cases": 0,
        "trials": 0,
        "missing": {},
        "duplicates": {},
        "unplanned": {},
        "bad_lines": 0,
        "unresolved_errors": {},
        "error_rows": 0,
    }
    rows_by_case: dict[str, list[dict]] = {}
    for cid in case_ids:
        path = cache / version / f"{cid}.jsonl"
        rows, bad = read_file(path) if path.exists() else ([], 0)
        out["bad_lines"] += bad
        if rows:
            out["cases"] += 1
        out["trials"] += len(rows)
        seeds = [r["seed"] for r in rows]
        have = set(seeds)
        if missing := sorted(want - have):
            out["missing"][cid] = missing
        if dups := sorted({s for s in seeds if seeds.count(s) > 1}):
            out["duplicates"][cid] = dups
        if extra := sorted(have - want):
            out["unplanned"][cid] = extra
        err_path = path.with_suffix(".errors.jsonl")
        if err_path.exists():
            errs, bad = read_file(err_path)
            out["bad_lines"] += bad
            out["error_rows"] += len(errs)
            if open_errs := sorted({r["seed"] for r in errs} - have):
                out["unresolved_errors"][cid] = open_errs
        rows_by_case[cid] = rows
    out["rows_by_case"] = rows_by_case
    return out


def _models(rows_by_case: dict[str, list[dict]]) -> dict[str, list[str]]:
    """Each model the rows name, with every digest they record for it."""
    seen: dict[str, set[str]] = {}
    for rs in rows_by_case.values():
        for r in rs:
            seen.setdefault(str(r.get("model")), set()).add(str(r.get("model_digest")))
    return {m: sorted(d) for m, d in sorted(seen.items())}


def check(cache: Path, versions: list[str] | None = None) -> dict:
    """Every version's report, and whether each version's rows can be compared with v0's."""
    case_ids = [c.id for c in load_cases()]
    versions = versions or registered_versions()
    reports = {v: check_version(cache, v, case_ids) for v in versions}
    v0_by_case = reports[V0]["rows_by_case"] if V0 in reports else {}
    v0_rows = {c: rs for c, rs in v0_by_case.items() if rs}
    for rep in reports.values():
        rows = {c: rs for c, rs in rep.pop("rows_by_case").items() if rs}
        # v0 against itself flags a v0 whose jobs ran different weights or settings.
        rep["not_comparable"] = not_comparable(v0_rows, rows) if rows and v0_rows else None
        rep["batches"] = sorted({str(r.get("batch")) for rs in rows.values() for r in rs})
        rep["models"] = _models(rows)
        rep["complete"] = (
            rep["cases"] == len(case_ids)
            and not rep["missing"]
            and not rep["duplicates"]
            and not rep["bad_lines"]
            and not rep["unresolved_errors"]
            and rep["not_comparable"] is None
        )
    # The folder's name only: the report is committed, and a full path is one machine's.
    return {"cache": Path(cache).name, "cases": len(case_ids), "versions": reports}


def summary(result: dict) -> list[str]:
    lines = [f"cache {result['cache']}, {result['cases']} cases"]
    for v, r in result["versions"].items():
        n_missing = sum(len(s) for s in r["missing"].values())
        state = "complete" if r["complete"] else f"{n_missing} trials missing"
        if r["trials"] == 0:
            state = "no trials yet"
        notes = []
        for key in ("duplicates", "unplanned", "unresolved_errors"):
            if r[key]:
                notes.append(f"{key} on {len(r[key])} case(s)")
        if r["bad_lines"]:
            notes.append(f"{r['bad_lines']} unreadable line(s)")
        if r["not_comparable"]:
            notes.append(f"not comparable: {r['not_comparable']}")
        extra = f" ({', '.join(notes)})" if notes else ""
        models = ", ".join(
            f"{m.split('/')[-1]} {d[:12]}" for m, ds in r["models"].items() for d in ds
        )
        extra += f" [{models}]" if models else ""
        lines.append(f"{v:36s} {r['trials']:5d} trials, {r['cases']:2d} cases, {state}{extra}")
    return lines


def merge(a: Path, b: Path, out: Path) -> list[str]:
    """Copy both caches into `out`. Refuses a trial file both hold, unless identical.

    Infrastructure error logs (`.errors.jsonl`) are kept from both, one after the other.
    """
    clashes = []
    for f in sorted(b.rglob("*.jsonl")):
        twin = a / f.relative_to(b)
        is_trials = not f.name.endswith(".errors.jsonl")
        if is_trials and twin.exists() and twin.read_bytes() != f.read_bytes():
            clashes.append(str(f.relative_to(b)))
    if clashes:
        return clashes
    for src in (a, b):
        for f in sorted(src.rglob("*.jsonl")):
            dest = out / f.relative_to(src)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                shutil.copy2(f, dest)
            elif f.name.endswith(".errors.jsonl"):
                with dest.open("a", encoding="utf-8") as d:
                    d.write(f.read_text(encoding="utf-8"))
    return []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("cache", nargs="?", help="the trial cache to check")
    ap.add_argument(
        "--partial",
        action="store_true",
        help="exit 1 only on an unreadable line or a duplicate trial, and list the rest",
    )
    ap.add_argument("--version", action="append", help="only these versions")
    ap.add_argument("--json", help="also write the full report here")
    ap.add_argument("--merge", nargs=2, metavar=("A", "B"), help="merge two caches into --out")
    ap.add_argument("--out", help="the merged cache (a new directory)")
    a = ap.parse_args(argv)
    if a.merge:
        if not a.out or Path(a.out).exists():
            print("cachecheck: --merge needs --out, a directory that does not exist yet")
            return 2
        clashes = merge(Path(a.merge[0]), Path(a.merge[1]), Path(a.out))
        for c in clashes:
            print(f"cachecheck: both caches hold {c}, and they differ")
        if clashes:
            print("cachecheck: nothing merged. Each version must run on one account.")
            return 1
        print(f"cachecheck: merged into {a.out}")
        return 0
    if not a.cache:
        ap.error("give a cache to check, or --merge A B --out OUT")
    result = check(Path(a.cache), a.version)
    print("\n".join(summary(result)))
    if a.json:
        text = json.dumps(result, indent=1, sort_keys=True) + "\n"
        Path(a.json).write_text(text, encoding="utf-8")
    # Damage stops even a partial check: the runner, `evaluate` and the oracle stop on an
    # unreadable line, and a duplicate would count one trial twice. A version that cannot
    # be compared with v0 gets the verdict "not compared" (prereg.md), and an error no
    # later trial replaced is a missing trial, so a partial check lists both and goes on.
    damaged = any(r["bad_lines"] or r["duplicates"] for r in result["versions"].values())
    complete = all(r["complete"] for r in result["versions"].values())
    if damaged:
        return 1
    return 0 if complete or a.partial else 1


if __name__ == "__main__":
    sys.exit(main())
