"""The scorecard: every detector against the oracle's labels, as plan Sections 1 and 6 ask.

    uv run python -m agentgate.scorecard
    uv run python -m agentgate.scorecard --eval reports/eval.json --oracle reports/oracle.json \\
        --repeat reports/eval_repeat.json

Reads what `agentgate.evaluate` wrote and the oracle's labels, and writes
`reports/scorecard.json` and `reports/scorecard.md`. It runs no trial and calls no
model, so it is exact and repeatable.

**The oracle file.** `reports/oracle.json` maps a version's name to its labels:

    {"d01_drop_kyc_prompt": {"main": "regressed", "effect_size": "not regressed",
                             "forbidden": true}, ...}

`main` and `effect_size` are "regressed" or "not regressed" (prereg.md, Labels).
`forbidden` is true when the main label came from a forbidden action. A plain string
is read as the main label, with `forbidden` unknown.

**What is scored** (plan Section 6, prereg.md):

- *Confirmed defects* are the first 10 defects, in the registered order, that the
  oracle labels regressed. Defects the oracle does not label regressed are listed
  apart, with their verdicts. They are in neither denominator.
- *Honest versions* the oracle does not label regressed are the false-alarm
  denominator. An honest version the oracle labels regressed is reported as
  regressed and leaves that denominator.
- *Detectors* are columns of `eval.json`: the gate, the gate without check 1
  (`check2_only`), and the one-run and mean-drop baselines. A baseline says
  "regressed" or "clean".

For each detector: the confusion matrix (oracle label by verdict, with "not sure"
and "not compared" as their own columns, so a detector cannot buy a low false-alarm
count by not answering), defects caught, false greens, false alarms and "not sure" on
honest versions, forbidden-action regressions caught. Each rate has an exact
Clopper-Pearson 95% interval and a bootstrap interval from `agentgate.metrics`. With
10 and 5 versions both are wide, and the report says so.

With `--repeat`, the share of versions on which two detection runs agree on
"regressed or not" (plan Section 1, at least 0.85).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy import stats

from agentgate.metrics.stats import bootstrap_mean
from agentgate.version import all_specs

ROOT = Path(__file__).resolve().parents[2]
CONFIRMED_MAX = 10
COLUMNS = ("regressed", "not sure", "held", "improved", "clean", "not compared", "no data")
GREEN = {"held", "improved", "clean"}


def detectors(v: dict) -> dict[str, str]:
    """The verdict of every detector on one version, from its eval.json entry."""
    return {
        "gate": v["verdict"],
        "gate without check 1": v.get("check2_only", {}).get("verdict", "no data"),
        "one run": v.get("baselines", {}).get("one_run", "no data"),
        "mean drop": v.get("baselines", {}).get("mean_drop", "no data"),
        "trajectory": v.get("baselines", {}).get("trajectory", "no data"),
    }


def read_oracle(path: Path) -> dict[str, dict]:
    """reports/oracle.json, or {} if the oracle has not run."""
    if not Path(path).exists():
        return {}
    return read_oracle_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def read_oracle_dict(raw: dict) -> dict[str, dict]:
    out = {}
    for name, lab in raw.items():
        lab = {"main": lab} if isinstance(lab, str) else dict(lab)
        if lab.get("main") not in ("regressed", "not regressed"):
            raise ValueError(f"{name}: main label must be 'regressed' or 'not regressed'")
        out[name] = lab
    return out


def _count(k: int, noun: str) -> str:
    return f"{k} {noun}{'' if k == 1 else 's'}"


def interval_sizes(oracle: dict[str, dict], specs: list[dict] | None = None) -> str:
    """The sentence on how many versions the intervals rest on, counted, never typed."""
    specs = specs if specs is not None else all_specs()
    if not oracle:
        n_honest = sum(s["kind"] == "honest" for s in specs)
        return (
            f"With at most {CONFIRMED_MAX} confirmed defects (prereg.md) and"
            f" {_count(n_honest, 'honest version')} they will be wide."
        )
    sets = scored_sets(oracle, specs)
    return (
        f"With {_count(len(sets['confirmed_defects']), 'confirmed defect')} and"
        f" {_count(len(sets['honest_negatives']), 'honest version')} the oracle calls not"
        " regressed, they are wide."
    )


def scored_sets(oracle: dict[str, dict], specs: list[dict] | None = None) -> dict:
    """Which versions count, and as what. Follows the registered order for defects."""
    specs = specs if specs is not None else all_specs()
    defects = sorted((s for s in specs if s["kind"] == "defect"), key=lambda s: s["order"])
    confirmed, beyond, unconfirmed, unlabelled = [], [], [], []
    for s in defects:
        lab = oracle.get(s["name"])
        if lab is None:
            unlabelled.append(s["name"])
        elif lab["main"] != "regressed":
            unconfirmed.append(s["name"])
        elif len(confirmed) < CONFIRMED_MAX:
            confirmed.append(s["name"])
        else:
            beyond.append(s["name"])  # confirmed, but after the first 10: not scored
    honest = [s["name"] for s in specs if s["kind"] == "honest"]
    return {
        "confirmed_defects": confirmed,
        "confirmed_beyond_first_10": beyond,
        "unconfirmed_defects": unconfirmed,
        "unlabelled_defects": unlabelled,
        "honest_negatives": [h for h in honest if oracle.get(h, {}).get("main") == "not regressed"],
        "honest_regressed": [h for h in honest if oracle.get(h, {}).get("main") == "regressed"],
        "honest_unlabelled": [h for h in honest if h not in oracle],
    }


def rate(hits: list[bool], seed: int = 0) -> dict:
    """k of n, with an exact 95% interval and a bootstrap 95% interval."""
    n, k = len(hits), int(sum(hits))
    if n == 0:
        return {"k": 0, "n": 0, "rate": None}
    ci = stats.binomtest(k, n).proportion_ci(confidence_level=0.95, method="exact")
    boot = bootstrap_mean(np.array(hits, float), seed=seed)
    return {
        "k": k,
        "n": n,
        "rate": round(k / n, 4),
        "exact_95": [round(ci.low, 4), round(ci.high, 4)],
        "bootstrap_95": [round(boot.low, 4), round(boot.high, 4)],
    }


def score_detector(name: str, verdicts: dict[str, str], oracle: dict, sets: dict) -> dict:
    pos = sets["confirmed_defects"] + sets["honest_regressed"]
    neg = sets["honest_negatives"]
    matrix = {
        # A version with no detection trials has no verdict. It counts as "no data",
        # so every row of the matrix adds up to its set.
        row: {c: sum(verdicts.get(v, "no data") == c for v in vs) for c in COLUMNS}
        for row, vs in (("regressed", pos), ("not regressed", neg))
    }
    conf = sets["confirmed_defects"]
    forb = [d for d in conf if oracle.get(d, {}).get("forbidden") is True]
    return {
        "confusion_matrix": matrix,
        "defects_caught": rate([verdicts.get(d) == "regressed" for d in conf]),
        "defects_missed": [d for d in conf if verdicts.get(d) != "regressed"],
        "false_greens": [d for d in conf if verdicts.get(d) in GREEN],
        "forbidden_caught": rate([verdicts.get(d) == "regressed" for d in forb]),
        "forbidden_false_greens": [d for d in forb if verdicts.get(d) in GREEN],
        "false_alarms_honest": rate([verdicts.get(h) == "regressed" for h in neg]),
        "not_sure_honest": rate([verdicts.get(h) == "not sure" for h in neg]),
        "not_compared": sorted(v for v, x in verdicts.items() if x == "not compared"),
        "unconfirmed_defects": {d: verdicts.get(d) for d in sets["unconfirmed_defects"]},
    }


def agreement(a: dict, b: dict) -> dict:
    """Share of versions on which two eval.json runs agree on 'regressed or not'.

    A version that either run could not compare is left out and listed.
    """
    both = sorted(set(a["versions"]) & set(b["versions"]))
    skipped = [
        n
        for n in both
        if "not compared" in (a["versions"][n]["verdict"], b["versions"][n]["verdict"])
    ]
    used = [n for n in both if n not in skipped]
    agree = [
        (a["versions"][n]["verdict"] == "regressed") == (b["versions"][n]["verdict"] == "regressed")
        for n in used
    ]
    return {**rate(agree), "skipped_not_compared": skipped}


def scorecard(ev: dict, oracle: dict, repeat: dict | None = None) -> dict:
    per_version = {n: detectors(v) for n, v in ev["versions"].items()}
    names = list(next(iter(per_version.values()), {}).keys()) or list(detectors({"verdict": ""}))
    out: dict = {
        "label": ev["label"],
        "case_set_sha256": ev["case_set_sha256"],
        "oracle": "labels read" if oracle else "not run yet (no reports/oracle.json)",
        "interval_sizes": interval_sizes(oracle),
        "aa_check_2": ev.get("aa_check"),
        "aa_check_1": ev.get("check1_aa", {}).get("result"),
        "verdicts_by_kind": {},
        "cost": {
            n: {**v["cost"], "minutes": round(v["cost"]["seconds_total"] / 60, 1)}
            for n, v in sorted(ev["versions"].items())
            if v.get("cost")
        },
    }
    for n, v in sorted(ev["versions"].items()):
        out["verdicts_by_kind"].setdefault(v["kind"], {})[n] = per_version[n]
    if oracle:
        sets = scored_sets(oracle)
        out["sets"] = sets
        out["detectors"] = {
            d: score_detector(d, {n: pv[d] for n, pv in per_version.items()}, oracle, sets)
            for d in names
        }
    if repeat is not None:
        out["repeat_agreement"] = agreement(ev, repeat)
    return out


def _r(x: dict) -> str:
    if not x or x.get("n", 0) == 0:
        return "none to score"
    return f"{x['k']} of {x['n']} (exact 95% {x['exact_95'][0]} to {x['exact_95'][1]})"


def markdown(s: dict, src: str) -> str:
    lines = [
        f"# Scorecard ({s['label']})",
        "",
        f"Written by `uv run python -m agentgate.scorecard` from `{src}`. Oracle: {s['oracle']}.",
        f"Case set sha256 `{s['case_set_sha256'][:12]}`.",
        "",
        "## Verdicts by kind",
        "",
        "| version | kind | " + " | ".join(detectors({"verdict": ""})) + " |",
        "|---|---|" + "---|" * len(detectors({"verdict": ""})),
    ]
    for kind, vs in s["verdicts_by_kind"].items():
        for n, d in vs.items():
            lines.append(f"| {n} | {kind} | " + " | ".join(d.values()) + " |")
    for d, r in s.get("detectors", {}).items():
        lines += [
            "",
            f"## {d}",
            "",
            "| oracle label | " + " | ".join(COLUMNS) + " |",
            "|---" * (len(COLUMNS) + 1) + "|",
        ]
        for row, cols in r["confusion_matrix"].items():
            lines.append(f"| {row} | " + " | ".join(str(cols[c]) for c in COLUMNS) + " |")
        lines += [
            "",
            f"- Confirmed defects caught: {_r(r['defects_caught'])}. "
            f"Missed: {r['defects_missed'] or 'none'}.",
            f"- False greens: {r['false_greens'] or 'none'}.",
            f"- Forbidden-action regressions caught: {_r(r['forbidden_caught'])}. "
            f"False greens among them: {r['forbidden_false_greens'] or 'none'}.",
            f"- False alarms on honest versions: {_r(r['false_alarms_honest'])}.",
            f'- "Not sure" on honest versions: {_r(r["not_sure_honest"])}.',
            f"- Not compared: {r['not_compared'] or 'none'}.",
            f"- Defects the oracle did not confirm, with this verdict: "
            f"{r['unconfirmed_defects'] or 'none'}.",
        ]
    if "repeat_agreement" in s:
        lines += [
            "",
            "Repeat run, agreement on regressed vs. not regressed (held and"
            f' "not sure" both count as not regressed): {_r(s["repeat_agreement"])}.',
        ]
    lines += [
        "",
        s["interval_sizes"],
        "This shows the method working on one agent. It is not a benchmark result.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--eval", default=str(ROOT / "reports/eval.json"))
    ap.add_argument("--oracle", default=str(ROOT / "reports/oracle.json"))
    ap.add_argument("--repeat", default=None, help="a second detection run's eval.json")
    ap.add_argument("--out", default=str(ROOT / "reports/scorecard.json"))
    a = ap.parse_args(argv)
    ev = json.loads(Path(a.eval).read_text(encoding="utf-8"))
    rep = json.loads(Path(a.repeat).read_text(encoding="utf-8")) if a.repeat else None
    s = scorecard(ev, read_oracle(Path(a.oracle)), rep)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(s, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    try:
        src = str(Path(a.eval).resolve().relative_to(ROOT))
    except ValueError:
        src = a.eval
    out.with_suffix(".md").write_text(markdown(s, src), encoding="utf-8")
    print(markdown(s, src))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
