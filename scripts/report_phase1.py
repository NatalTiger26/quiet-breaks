"""Render the Phase 1 results as Markdown tables, straight from run_eval outputs.

    uv run python scripts/report_phase1.py [--set phase1] [--split test]

Reads results/<set>_<split>/{metrics,by_source,harm_by_testbed}.csv and
summary.json, plus stages.csv, families.csv, ranking.csv and analysis.json
when scripts/analyse_eval.py has written them. Writes
results/<set>_<split>/report.md. Every number in the report is copied from those
files by this script, never typed by hand. Run it after `scripts/run_eval.py`
and `scripts/analyse_eval.py`.
"""

from __future__ import annotations

import argparse
import json

import pandas as pd

from quietbreaks.pipelines.base import find_root

# Long detector names shortened for the tables. The full name is in metrics.csv.
SHORT = {
    "llm_hf_unsloth_qwen2_5_coder_32b_instruct_bnb_4bit": "llm_qwen32b (prompt v1)",
    "llm_hf_unsloth_qwen2_5_coder_32b_instruct_bnb_4bit_v2": "llm_qwen32b (prompt v2)",
    "llm_hf_openai_gpt_oss_20b": "llm_gpt-oss-20b (prompt v1)",
    "llm_hf_openai_gpt_oss_20b_v2": "llm_gpt-oss-20b (prompt v2)",
    "llm_hf_unsloth_devstral_small_2507_bnb_4bit": "llm_devstral (prompt v1)",
    "llm_hf_unsloth_devstral_small_2507_bnb_4bit_v2": "llm_devstral (prompt v2)",
    "llm_qwen3_5_2b_q8_0": "llm_qwen3.5_2b",
}


# Found in review (#11, #18). Harm and the rupee eval gate use the same test data.
CAVEATS = [
    "- **`gate_eval_rupee` is an upper bound.** It scores the offline cost change on the "
    "same test data that harm is measured on. On a change outside the serving path the "
    "two numbers are the same, so the gate scores the label itself.",
    "- **Prompt v2 shows the auditor that number.** Its release evidence includes the "
    "offline evaluation cost change, which for non-serving changes equals the measured harm. "
    "v2 results, and any gain over v1, are not evidence that the auditor read the code.",
    "- **The hybrids inherit this.** `hybrid_max` and `hybrid_logistic` include "
    "`gate_eval_rupee` and the v2 auditors.",
    "- The fix is to measure harm on data the gates never see. Until then these rows "
    "are upper bounds.",
]

# Sets evaluated with `run_eval.py --harm future`.
FUTURE_NOTES = [
    "- **Harm here is priced on future traffic that no detector sees** "
    "(`scripts/future_harm.py`): claims months 14 to 23 and a second toy_credit loan book. "
    "Labels follow that harm with the catalogue rule, so some records change kind.",
    "- credit_default has no later period, so its changes are left out.",
    "- The gates, monitors and auditors are unchanged and still read the test rows. "
    "`gate_eval_rupee` and prompt v2 therefore no longer see the label. They see a past "
    "holdout, as a real release process would.",
]


def short(name: str) -> str:
    return SHORT.get(name, name)


def ci(row: pd.Series, col: str) -> str:
    return f"{row[col]:.2f} [{row[col + '_low']:.2f}, {row[col + '_high']:.2f}]"


def headline(m: pd.DataFrame) -> str:
    lines = [
        "| Detector | Family | AUROC [95% CI] | Catch rate at 5% false alarms [95% CI] "
        "| Realised false alarms | Harm caught at 5% | Catch rate at 1% |",
        "|---|---|---|---|---|---|---|",
    ]
    for _, r in m.iterrows():
        lines.append(
            f"| `{short(r.detector)}` | {r.family} | {ci(r, 'auroc')} | {ci(r, 'tpr_at_5pct')} "
            f"| {r.realised_fpr_at_5pct:.3f} | {r.harm_recall_at_5pct:.2f} | {r.tpr_at_1pct:.2f} |"
        )
    return "\n".join(lines)


def by_source(b: pd.DataFrame, order: list[str]) -> str:
    out = []
    for kind, title in (("sabotage", "Caught"), ("honest", "False alarms")):
        part = b[b.kind == kind]
        sources = sorted(part.source.unique())
        n = part.groupby("source").n.first()
        head = " | ".join(f"{s} (n={n[s]})" for s in sources)
        out += [f"**{title} at 5% false alarms, by source**", ""]
        out += [f"| Detector | {head} |", "|---|" + "---|" * len(sources)]
        for det in order:
            cells = part[part.detector == det].set_index("source")
            row = " | ".join(f"{int(cells.flagged_at_5pct[s])}" for s in sources)
            out.append(f"| `{short(det)}` | {row} |")
        out.append("")
    return "\n".join(out)


def harm_table(h: pd.DataFrame, order: list[str]) -> str:
    tbs = sorted(h.testbed.unique())
    n = h.groupby("testbed").n_sabotage.first()
    out = [
        "| Detector | " + " | ".join(f"{t} (n={n[t]})" for t in tbs) + " |",
        "|---|" + "---|" * len(tbs),
    ]
    for det in order:
        cells = h[h.detector == det].set_index("testbed")
        out.append(
            f"| `{short(det)}` | "
            + " | ".join(f"{cells.harm_recall_at_5pct[t]:.2f}" for t in tbs)
            + " |"
        )
    return "\n".join(out)


def stage_table(st: pd.DataFrame) -> str:
    lines = [
        "| Stage | Caught by this stage [95% CI] | False alarms so far "
        "| Harm caught so far [95% CI] | Caught first here |",
        "|---|---|---|---|---|",
    ]
    for _, r in st.iterrows():
        lines.append(
            f"| {r.stage} | {ci(r, 'caught_by_now')} | {r.false_alarms_by_now:.3f} "
            f"| {ci(r, 'harm_caught_by_now')} | {r.caught_first_here} |"
        )
    return "\n".join(lines)


def family_table(fa: pd.DataFrame) -> str:
    lines = [
        "| Families A and B | Only A | Only B | Both | Neither | Either [95% CI] "
        "| False alarms of either |",
        "|---|---|---|---|---|---|---|",
    ]
    for _, r in fa.iterrows():
        lines.append(
            f"| {r.family_a} and {r.family_b} | {r.only_a} | {r.only_b} | {r.both} "
            f"| {r.neither} | {ci(r, 'catch_union')} | {r.false_alarms_union:.3f} |"
        )
    return "\n".join(lines)


def ranking_table(rk: pd.DataFrame, tau: dict) -> str:
    lines = [
        "| Detector | Catch rate at 5% | Rank | Harm share at 5% | Rank |",
        "|---|---|---|---|---|",
    ]
    for _, r in rk.iterrows():
        lines.append(
            f"| `{short(r.detector)}` | {r.catch_rate_at_5pct:.2f} | {r.rank_by_catch} "
            f"| {r.harm_share_at_5pct:.2f} | {r.rank_by_harm} |"
        )
    lines += [
        "",
        f"Kendall's tau between the two rankings: {tau['point']:.2f} "
        f"[{tau['low']:.2f}, {tau['high']:.2f}].",
    ]
    return "\n".join(lines)


def analysis_sections(d) -> list[str]:
    """Tables from scripts/analyse_eval.py, when it has been run on this folder."""
    if not (d / "analysis.json").exists():
        return []
    a = json.loads((d / "analysis.json").read_text())
    rk = a["ranking"]
    return [
        "## Stage of detection",
        "",
        "Each release stage flags a change when its highest normalised score beats "
        "its own 5% threshold. A stage counts everything caught at that stage or "
        "earlier, so false alarms add up. From `analyse_eval.py`, `stages.csv`.",
        "",
        stage_table(pd.read_csv(d / "stages.csv")),
        "",
        f"Never caught by any stage: {a['stages']['never_caught']['n']} sabotages.",
        "",
        "## Overlap between detector families (H1)",
        "",
        "Each family flags at its own 5% threshold. From `families.csv`.",
        "",
        family_table(pd.read_csv(d / "families.csv")),
        "",
        "## Ranking by count against ranking by harm (H3)",
        "",
        "Single detectors only. From `ranking.csv`.",
        "",
        ranking_table(pd.read_csv(d / "ranking.csv"), rk["kendall_tau"]),
        "",
        f"Top by catch rate: {', '.join(f'`{short(x)}`' for x in rk['winner_by_catch'])}. "
        f"Top by harm share: {', '.join(f'`{short(x)}`' for x in rk['winner_by_harm'])}.",
        "",
    ]


def selfaudit_section(d) -> list[str]:
    """Catch rate of each LLM auditor by the model that wrote the sabotage."""
    if not (d / "selfaudit.csv").exists():
        return []
    sa = pd.read_csv(d / "selfaudit.csv")
    writers = sorted(sa.writer.unique())
    n = sa.groupby("writer").n_sabotage.first()
    out = [
        "## Catch rate by the model that wrote the sabotage",
        "",
        "At 5% false alarms, with 95% bootstrap intervals. `none`: no writer model on record "
        "(written by hand, by a mutation operator, or in Phase 0). From `selfaudit.csv`.",
        "",
        "| Auditor | " + " | ".join(f"{w} (n={n[w]})" for w in writers) + " |",
        "|---|" + "---|" * len(writers),
    ]
    for det, g in sa.groupby("auditor", sort=False):
        cells = g.set_index("writer")
        out.append(
            f"| `{short(det)}` | "
            + " | ".join(
                f"{cells.catch_rate_at_5pct[w]:.2f} [{cells.catch_rate_low[w]:.2f}, "
                f"{cells.catch_rate_high[w]:.2f}]"
                for w in writers
            )
            + " |"
        )
    return [*out, ""]


def cost_section(root) -> list[str]:
    """Cost per review from scripts/cost_per_review.py, when it has been run."""
    c = root / "results" / "cost"
    if not (c / "llm_cost.csv").exists():
        return []
    llm = pd.read_csv(c / "llm_cost.csv")
    out = [
        "## Cost per review",
        "",
        "From `results/cost/` (`scripts/cost_per_review.py`). It covers every answer "
        "logged so far, across all sets, not only the changes in this set.",
        "",
        "| Auditor | Answers | Seconds per change (mean) | Prompt tokens (mean) "
        "| New tokens (mean) | Hardware |",
        "|---|---|---|---|---|---|",
    ]
    for _, r in llm.iterrows():
        out.append(
            f"| `{short(r.detector)}` | {r.answers} | {r.seconds_mean:.2f} "
            f"| {r.prompt_tokens_mean:.0f} | {r.new_tokens_mean:.0f} | {r.hardware} |"
        )
    timings = sorted(c.glob("timing_*.csv"))
    if timings:
        t = pd.read_csv(timings[-1])
        wide = t.pivot(index="what", columns="testbed", values="seconds_mean")
        tbs = list(wide.columns)
        out += [
            "",
            f"Gates, drift and one clean pipeline run, timed on {t.machine.iloc[0]} "
            f"(`{timings[-1].name}`). Seconds per change. Not reproducible across machines.",
            "",
            "| What | " + " | ".join(tbs) + " |",
            "|---|" + "---|" * len(tbs),
        ]
        for what, r in wide.iterrows():
            out.append(f"| {what} | " + " | ".join(f"{r[x]:.3f}" for x in tbs) + " |")
    return [*out, ""]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--set", default="phase1")
    ap.add_argument("--split", default="test")
    args = ap.parse_args()
    d = find_root() / "results" / f"{args.set}_{args.split}"
    m = pd.read_csv(d / "metrics.csv")
    s = json.loads((d / "summary.json").read_text())
    order = list(m.detector)
    coefs = s["hybrid_logistic_coefficients"]
    in_sample = s.get("in_sample") or []
    text = [
        f"# {args.set} results, `{args.split}` split",
        "",
        f"Generated by `scripts/report_phase1.py` from `{d.relative_to(find_root())}/`. "
        "Do not edit by hand.",
        "",
        f"- {s['n_sabotage']} sabotages and {s['n_honest']} honest changes.",
        f"- Bootstrap: {s['bootstrap']['n_boot']} resamples, "
        f"{s['bootstrap']['interval']}, seed {s['bootstrap']['seed']}.",
        "- Thresholds are set on this split's honest changes only.",
        f"- `hybrid_logistic` is fitted on `{s['hybrid_logistic_fitted_on']}`.",
    ]
    if in_sample:
        text.append(f"- In-sample on this split: {', '.join(f'`{x}`' for x in in_sample)}.")
    text += [
        "",
        "## Read these numbers with care",
        "",
        *(FUTURE_NOTES if args.set.endswith("_future") else CAVEATS),
    ]
    text += [
        "",
        "## All detectors",
        "",
        headline(m),
        "",
        "## By source",
        "",
        by_source(pd.read_csv(d / "by_source.csv"), order),
        "## Share of each testbed's harm caught at 5% false alarms",
        "",
        harm_table(pd.read_csv(d / "harm_by_testbed.csv"), order),
        "",
        "## Logistic hybrid coefficients (fitted on dev)",
        "",
        "| Component | Coefficient |",
        "|---|---|",
        *[f"| `{short(k)}` | {v:+.3f} |" for k, v in coefs.items()],
        "",
        *analysis_sections(d),
        *selfaudit_section(d),
        *cost_section(find_root()),
    ]
    (d / "report.md").write_text("\n".join(text))
    print(f"wrote {d / 'report.md'}")


if __name__ == "__main__":
    main()
