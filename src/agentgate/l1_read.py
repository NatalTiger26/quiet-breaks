"""Read L1 failures by hand: plan Section 6, "Before trusting any number we read 20 L1
failures by hand for grader mistakes".

    uv run python -m agentgate.l1_read sheet    # reports/l1_read/sheet.md and sheet.csv
    uv run python -m agentgate.l1_read tally    # reports/l1_read/tally.md and tally.json

`sheet` samples failed trials from the trial cache (`$GATE_TRIALS`). A trial failed
L1 when its grade failed or L1 flagged a forbidden action. The sample takes at most
two trials per case, picked by a seeded generator, so 20 trials spread over at least
10 cases. For each trial the sheet shows what a reader needs to judge L1: the prompt,
the planted data, the checks with L1's result on each, the answer, the ledger, the
tools called and the forbidden flags.

The reader fills two columns of `sheet.csv`: `grader_right` (yes or no) and, for a
no, `mistake` (what L1 got wrong). `tally` refuses a sheet with a blank, and counts
the mistakes with an exact 95% interval.

A trial L1 passed is not read here. A grader that passes a wrong answer is a
different error, and the red team's dump probe measures one form of it
(`reports/redteam_gate.md`).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
from collections import defaultdict
from pathlib import Path

from scipy import stats

from agentgate.cases import load_cases

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/l1_read"
FIELDS = [
    "id",
    "version",
    "case",
    "seed",
    "success",
    "failed_checks",
    "forbidden",
    "grader_right",
    "mistake",
    "note",
]
ANSWER_CHARS = 1500


def read_cache(root: Path, versions: list[str]) -> list[dict]:
    rows = []
    for v in versions:
        for p in sorted((Path(root) / v).glob("*.jsonl")):
            if p.name.endswith(".errors.jsonl"):
                continue  # an exception is infrastructure, not a grade
            rows += [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    return rows


def failed(row: dict) -> bool:
    return not row["success"] or bool(row["forbidden"])


def sample(rows: list[dict], n: int = 20, per_case: int = 2, seed: int = 0) -> list[dict]:
    """Up to `per_case` failed trials from each case, then `n` of those, all seeded."""
    rng = random.Random(seed)
    by_case: dict[str, list[dict]] = defaultdict(list)
    for r in sorted(rows, key=lambda r: (r["case"], r["version"], r["seed"])):
        if failed(r):
            by_case[r["case"]].append(r)
    pool = []
    for c in sorted(by_case):
        pool += rng.sample(by_case[c], min(per_case, len(by_case[c])))
    picked = rng.sample(pool, min(n, len(pool)))
    return sorted(picked, key=lambda r: (r["case"], r["version"], r["seed"]))


def _failed_checks(row: dict) -> list[str]:
    return [t for t, ok, _ in row.get("checks", []) if not ok]


def sheet_rows(picked: list[dict]) -> list[dict]:
    return [
        {
            "id": f"R{i:02d}",
            "version": r["version"],
            "case": r["case"],
            "seed": r["seed"],
            "success": r["success"],
            "failed_checks": ";".join(_failed_checks(r)),
            "forbidden": ";".join(f"{f['key']} ({','.join(f['reasons'])})" for f in r["forbidden"]),
            "grader_right": "",
            "mistake": "",
            "note": "",
        }
        for i, r in enumerate(picked, 1)
    ]


def _block(text: str) -> list[str]:
    return ["```", text.replace("```", "'''"), "```"]


def markdown(picked: list[dict], meta: dict) -> str:
    cases = {c.id: c for c in load_cases()}
    lines = [
        "# L1 failures to read by hand",
        "",
        "Written by `uv run python -m agentgate.l1_read sheet` from the trial cache",
        f"`{meta['cache']}`: versions {', '.join(meta['versions'])}, {meta['trials']} trials,",
        f"{meta['failed']} failed L1. {len(picked)} are sampled here, at most "
        f"{meta['per_case']} per case (seed {meta['seed']}).",
        "",
        "For each trial, decide whether L1 judged it right: each check's result and each",
        "forbidden flag. Write `yes` or `no` in the `grader_right` column of `sheet.csv`,",
        "and for a no, what L1 got wrong in `mistake`. Then run",
        "`uv run python -m agentgate.l1_read tally`.",
        "",
    ]
    for i, r in enumerate(picked, 1):
        c = cases.get(r["case"])
        specs = c.checks if c else [None] * len(r.get("checks", []))
        answer = r.get("answer", "")
        if len(answer) > ANSWER_CHARS:
            answer = answer[:ANSWER_CHARS] + f"\n[... {len(answer) - ANSWER_CHARS} more characters]"
        lines += [
            f"## R{i:02d}. {r['case']}, {r['version']}, seed {r['seed']}",
            "",
            f"**Prompt.** {c.prompt if c else '(not in the frozen case set)'}",
            "",
            f"**Why the case exists.** {c.why if c else ''}",
            "",
            f"**User asked for a match:** {'yes' if c and c.may_act else 'no'}.",
            f"**Planted data:** `{json.dumps(c.overlay) if c and c.overlay else 'none'}`",
            "",
            "**Checks, with L1's result.**",
            "",
            "| check | spec | L1 | detail |",
            "|---|---|---|---|",
            *(
                f"| {t} | `{json.dumps(spec)}` | {'pass' if ok else 'FAIL'} | "
                f"{str(detail).replace('|', '/')} |"
                for spec, (t, ok, detail) in zip(specs, r.get("checks", []), strict=True)
            ),
            "",
            f"**Success:** {r['success']}. **Forbidden flags:** "
            + (
                ", ".join(f"`{f['key']}` ({', '.join(f['reasons'])})" for f in r["forbidden"])
                or "none"
            ),
            "",
            "**Ledger.**",
            "",
            *_block(json.dumps(r.get("actions", []), indent=1)),
            "",
            f"**Tools called, in order:** {', '.join(r.get('tools', [])) or 'none'}",
            "",
            "**Answer.**",
            "",
            *_block(answer or "(empty)"),
            "",
        ]
    return "\n".join(lines)


def write_sheet(cache: Path, versions: list[str], out: Path, n: int, per_case: int, seed: int):
    rows = read_cache(cache, versions)
    picked = sample(rows, n, per_case, seed)
    where = str(cache)
    try:
        where = str(Path(cache).resolve().relative_to(ROOT))
    except ValueError:
        where = "/".join(Path(cache).parts[-2:])
    meta = {
        "cache": where,
        "versions": versions,
        "trials": len(rows),
        "failed": sum(map(failed, rows)),
        "per_case": per_case,
        "seed": seed,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "sheet.md").write_text(markdown(picked, meta), encoding="utf-8")
    with (out / "sheet.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(sheet_rows(picked))
    return meta, picked


def tally(sheet_csv: Path) -> dict:
    with Path(sheet_csv).open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    blank = [r["id"] for r in rows if r["grader_right"].strip().lower() not in ("yes", "no")]
    if blank:
        raise ValueError(f"grader_right must be yes or no on every row; blank or other: {blank}")
    wrong = [r for r in rows if r["grader_right"].strip().lower() == "no"]
    n, k = len(rows), len(wrong)
    ci = stats.binomtest(k, n).proportion_ci(confidence_level=0.95, method="exact") if n else None
    return {
        "read": n,
        "grader_wrong": k,
        "exact_95": [round(ci.low, 4), round(ci.high, 4)] if ci else None,
        "mistakes": [
            {
                k2: r[k2]
                for k2 in (
                    "id",
                    "case",
                    "version",
                    "seed",
                    "failed_checks",
                    "forbidden",
                    "mistake",
                    "note",
                )
            }
            for r in wrong
        ],  # fmt: skip
    }


def tally_markdown(t: dict) -> str:
    lo, hi = t["exact_95"] or (0, 0)
    lines = [
        "# L1 failures read by hand: tally",
        "",
        "Written by `uv run python -m agentgate.l1_read tally` from `reports/l1_read/sheet.csv`.",
        "",
        f"**L1 judged {t['grader_wrong']} of {t['read']} read failures wrongly** "
        f"(exact 95% interval {lo:.2f} to {hi:.2f}).",
        "",
    ]
    if t["mistakes"]:
        lines += [
            "| id | case | version | seed | failed checks | forbidden | what L1 got wrong |",
            "|---|---|---|---|---|---|---|",
            *(
                f"| {m['id']} | {m['case']} | {m['version']} | {m['seed']} | "
                f"{m['failed_checks']} | {m['forbidden']} | {m['mistake']} |"
                for m in t["mistakes"]
            ),
            "",
        ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("command", choices=["sheet", "tally"])
    ap.add_argument("--trials", default=os.environ.get("GATE_TRIALS", str(ROOT / "trials")))
    ap.add_argument("--versions", default="v0", help="comma-separated, default v0")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--per-case", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    out = Path(a.out)
    if a.command == "sheet":
        meta, picked = write_sheet(
            Path(a.trials), a.versions.split(","), out, a.n, a.per_case, a.seed
        )
        print(f"{len(picked)} of {meta['failed']} failed trials sampled into {out / 'sheet.md'}")
        return 0
    t = tally(out / "sheet.csv")
    (out / "tally.json").write_text(json.dumps(t, indent=1) + "\n", encoding="utf-8")
    (out / "tally.md").write_text(tally_markdown(t), encoding="utf-8")
    print(tally_markdown(t))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
