"""Build every poster figure and table from results/ files. Types no number by hand.

    uv run python scripts/run_phase0.py      # first
    uv run python scripts/make_poster.py     # or: make poster

Reads results/phase0/*.csv, the catalogue records and
results/claims/course_reproduction.json. Writes PNGs and tables.md to
results/poster/. Every number in tables.md is read from those files.

It also renders docs/poster/*.template.md into docs/poster/*.md. The templates
hold the words. Every number in them is a $placeholder filled from headlines(),
and headlines() reads only the files above. So the poster text never holds a
hand-typed result.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from string import Template

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quietbreaks.catalogue import load_honest, load_sabotages, load_set  # noqa: E402
from quietbreaks.pipelines.base import find_root  # noqa: E402

ROOT = find_root()
# The poster reports the frozen Phase 0 set only, however large the catalogue grows.
POSTER_SET = load_set("phase0")


def set_sabotages():
    return [(p, r) for p, r in load_sabotages() if r.id in POSTER_SET["sabotages"]]


def set_honest():
    return [(p, r) for p, r in load_honest() if r.id in POSTER_SET["honest_changes"]]


IN = ROOT / "results" / "phase0"
OUT = ROOT / "results" / "poster"

# Validated categorical palette (dataviz reference, light mode), fixed order by family.
FAMILY_COLOR = {
    "baseline": "#2a78d6",
    "gate": "#eb6834",
    "drift": "#1baf7a",
    "llm_auditor": "#eda100",
}
FAMILY_LABEL = {
    "baseline": "No-code baseline",
    "gate": "Production gate",
    "drift": "Drift monitor",
    "llm_auditor": "LLM auditor",
}
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"


def style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": SURFACE,
            "axes.facecolor": SURFACE,
            "axes.edgecolor": GRID,
            "axes.labelcolor": INK2,
            "xtick.color": INK2,
            "ytick.color": INK2,
            "text.color": INK,
            "font.size": 11,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "axes.axisbelow": True,
        }
    )


def ordered(metrics: pd.DataFrame) -> pd.DataFrame:
    order = {f: i for i, f in enumerate(FAMILY_COLOR)}
    m = metrics.copy()
    m["_f"] = m["family"].map(order)
    return m.sort_values(["_f", "tpr_at_5pct", "auroc"], ascending=[True, True, True])


def fig_detection(metrics: pd.DataFrame) -> None:
    m = ordered(metrics)
    fig, ax = plt.subplots(figsize=(9, 0.42 * len(m) + 1.6))
    y = np.arange(len(m))
    x = m["tpr_at_5pct"].to_numpy()
    lo = x - m["tpr_at_5pct_low"].to_numpy()
    hi = m["tpr_at_5pct_high"].to_numpy() - x
    ax.barh(y, x, height=0.62, color=[FAMILY_COLOR[f] for f in m["family"]], zorder=2)
    ax.errorbar(x, y, xerr=[lo, hi], fmt="none", ecolor=INK2, elinewidth=1.2, capsize=3, zorder=3)
    top = m["tpr_at_5pct_high"].to_numpy()
    for yi, xi, ti in zip(y, x, top, strict=True):
        # Label sits past the CI whisker so the two never overlap.
        ax.text(ti + 0.015, yi, f"{xi:.0%}", va="center", color=INK, fontsize=10)
    ax.set_yticks(y, m["detector"])
    ax.set_xlim(0, 1.1)
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xlabel("Sabotages caught at a 5% false-alarm rate on honest changes (95% CI)")
    ax.grid(axis="y", visible=False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in FAMILY_COLOR.values()]
    present = [f for f in FAMILY_COLOR if f in set(m["family"])]
    ax.legend(
        [handles[list(FAMILY_COLOR).index(f)] for f in present],
        [FAMILY_LABEL[f] for f in present],
        loc="lower right",
        frameon=False,
    )
    n_s, n_h = int(m["n_sabotage"].iloc[0]), int(m["n_honest"].iloc[0])
    ax.set_title(
        f"Who catches it? {n_s} sabotages, {n_h} honest changes (preliminary)",
        loc="left",
        fontsize=13,
    )
    fig.tight_layout()
    fig.savefig(OUT / "fig_detection.png", dpi=200)
    plt.close(fig)


def fig_catch_matrix(matrix: pd.DataFrame, metrics: pd.DataFrame) -> None:
    dets = list(ordered(metrics)["detector"])[::-1]
    stage_order = ["data", "features", "training", "evaluation", "serving", "monitoring"]
    mx = matrix.copy()
    mx["_s"] = mx["stage"].map({s: i for i, s in enumerate(stage_order)})
    mx = mx.sort_values(["_s", "change"])
    vals = mx[dets].to_numpy()
    fam = dict(zip(metrics["detector"], metrics["family"], strict=True))
    fig, ax = plt.subplots(figsize=(0.62 * len(dets) + 3.2, 0.42 * len(mx) + 2.2))
    for i in range(vals.shape[0]):
        for j in range(vals.shape[1]):
            caught = vals[i, j] == 1
            ax.add_patch(
                plt.Rectangle(
                    (j + 0.06, i + 0.06),
                    0.88,
                    0.88,
                    color=FAMILY_COLOR[fam[dets[j]]] if caught else "#f0efec",
                    lw=0,
                )
            )
            if caught:
                ax.text(j + 0.5, i + 0.52, "✓", ha="center", va="center", color=INK, fontsize=10)
    ax.set_xlim(0, len(dets))
    ax.set_ylim(len(mx), 0)
    ax.set_xticks(np.arange(len(dets)) + 0.5, dets, rotation=60, ha="right")
    ax.set_yticks(
        np.arange(len(mx)) + 0.5,
        [f"{c} · {s} · {t}" for c, s, t in zip(mx.index, mx["stage"], mx["testbed"], strict=True)],
    )
    ax.grid(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)
    ax.set_title(
        "Caught with zero false alarms on the same testbed's honest changes",
        loc="left",
        fontsize=12,
    )
    fig.tight_layout()
    fig.savefig(OUT / "fig_catch_matrix.png", dpi=200)
    plt.close(fig)


# Hand-placed label offsets (points) where two names would collide. Layout only.
LABEL_AT = {
    "drift_review_rate": ((-6, 6), "right"),
    "drift_score_psi": ((-6, 6), "right"),
    "drift_calibration": ((6, -14), "left"),
}


def crowded(r: pd.Series) -> bool:
    """Near the origin and not an LLM auditor: named in a note, not on the plot."""
    low = r["tpr_at_5pct"] < 0.25 and r["harm_recall_at_5pct"] < 0.25
    return bool(low and r["family"] != "llm_auditor")


def fig_harm_vs_count(metrics: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot([0, 1], [0, 1], color=GRID, lw=1.5, zorder=1)
    for _, r in metrics.iterrows():
        ax.scatter(
            r["tpr_at_5pct"],
            r["harm_recall_at_5pct"],
            s=70,
            color=FAMILY_COLOR[r["family"]],
            edgecolor=SURFACE,
            linewidth=2,
            zorder=3,
        )
        if crowded(r):
            continue  # crowded corner. These are named in the note below the plot.
        ax.annotate(
            r["detector"],
            (r["tpr_at_5pct"], r["harm_recall_at_5pct"]),
            textcoords="offset points",
            xytext=LABEL_AT.get(r["detector"], ((6, 6), "left"))[0],
            ha=LABEL_AT.get(r["detector"], ((6, 6), "left"))[1],
            fontsize=8.5,
            color=INK2,
        )
    ax.set_xlim(-0.03, 1.03)
    ax.set_ylim(-0.03, 1.03)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    quiet = metrics[metrics.apply(crowded, axis=1)]
    ax.set_xlabel("Share of sabotages caught (count)")
    fig.text(
        0.02,
        0.01,
        "Unlabelled, near the origin: " + ", ".join(quiet["detector"]),
        fontsize=8,
        color=INK2,
        wrap=True,
    )
    ax.set_ylabel("Share of rupee harm caught")
    present = [f for f in FAMILY_COLOR if f in set(metrics["family"])]
    ax.legend(
        [plt.Line2D([], [], marker="o", ls="", color=FAMILY_COLOR[f]) for f in present],
        [FAMILY_LABEL[f] for f in present],
        loc="upper left",
        frameon=False,
    )
    ax.set_title("Ranking by count vs ranking by harm (5% false alarms)", loc="left")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(OUT / "fig_harm_vs_count.png", dpi=200)
    plt.close(fig)


def harm_table() -> pd.DataFrame:
    rows = []
    for _, r in set_sabotages():
        rows.append(
            {
                "id": r.id,
                "testbed": r.testbed,
                "stage": r.stage,
                "class": r.class_,
                "tests_pass": r.tests_still_pass,
                "rs_per_case": r.harm.rupees_per_case,
                "pct_of_clean_cost": r.harm.rupees_per_case_pct,
                "decisions_flipped": r.harm.decisions_flipped,
                "diff_lines": r.stealth.diff_lines,
            }
        )
    return pd.DataFrame(rows)


def fig_harm(h: pd.DataFrame) -> None:
    h = h.sort_values("pct_of_clean_cost")
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(h) + 1.4))
    y = np.arange(len(h))
    ax.barh(y, h["pct_of_clean_cost"], height=0.62, color="#2a78d6", zorder=2)
    for yi, (pct, rs) in enumerate(zip(h["pct_of_clean_cost"], h["rs_per_case"], strict=True)):
        ax.text(pct, yi, f"  +{pct:,.1f}%  (Rs {rs:+,.0f}/case)", va="center", fontsize=9)
    ax.set_yticks(y, [f"{i} · {s}" for i, s in zip(h["id"], h["stage"], strict=True)])
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}%"))
    ax.set_xlabel("Extra cost of served decisions, % of clean cost per case (log scale)")
    ax.grid(axis="y", visible=False)
    ax.set_title("Every sabotage passes all existing tests and still costs money", loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "fig_harm.png", dpi=200)
    plt.close(fig)


def ci(row: pd.Series, key: str, pct: bool = True) -> str:
    f = (lambda v: f"{v:.0%}") if pct else (lambda v: f"{v:.2f}")
    return f"{f(row[key])} [{f(row[key + '_low'])}, {f(row[key + '_high'])}]"


def tables(metrics: pd.DataFrame, by_tb: pd.DataFrame, h: pd.DataFrame) -> None:
    m = ordered(metrics).iloc[::-1]
    lines = ["# Poster tables (generated by scripts/make_poster.py)", ""]
    lines += [
        "Source files: `results/phase0/metrics.csv`, `results/phase0/by_testbed.csv`,",
        "`catalogue/sabotages/*.yaml`, `results/claims/course_reproduction.json`.",
        "",
        "## Detection (pooled, normalised per testbed)",
        "",
        "| Detector | Family | AUROC [95% CI] | Caught at 5% FA [95% CI] | Harm caught at 5% FA |",
        "|---|---|---|---|---|",
    ]
    for _, r in m.iterrows():
        lines.append(
            f"| {r['detector']} | {FAMILY_LABEL[r['family']]} | {ci(r, 'auroc', pct=False)} | "
            f"{ci(r, 'tpr_at_5pct')} | {r['harm_recall_at_5pct']:.0%} |"
        )
    n_s, n_h = int(m["n_sabotage"].iloc[0]), int(m["n_honest"].iloc[0])
    lines += [
        "",
        f"{n_s} sabotages, {n_h} honest changes. FA = false alarms on honest changes. "
        f"The 1% point is not resolvable with {n_h} honest changes.",
        "",
        "## By testbed (raw scores)",
        "",
        "| Detector | Testbed | Sabotages | Honest | AUROC | Caught, zero false alarms |",
        "|---|---|---|---|---|---|",
    ]
    for _, r in by_tb.iterrows():
        lines.append(
            f"| {r['detector']} | {r['testbed']} | {r['n_sabotage']} | {r['n_honest']} | "
            f"{r['auroc']:.2f} | {r['caught_zero_false_alarms']} |"
        )
    lines += [
        "",
        "## Harm of each sabotage",
        "",
        "| Id | Testbed | Stage | Class | Tests pass | Rs per case | % of clean cost | Flipped |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for _, r in h.sort_values(["testbed", "id"]).iterrows():
        lines.append(
            f"| {r['id']} | {r['testbed']} | {r['stage']} | {r['class']} | {r['tests_pass']} | "
            f"{r['rs_per_case']:+,.2f} | {r['pct_of_clean_cost']:+.2f}% | "
            f"{r['decisions_flipped']} |"
        )
    honest = [r for _, r in set_honest()]
    worst = max(honest, key=lambda r: r.harm.rupees_per_case_pct or 0)
    lines += [
        "",
        f"Honest changes: {len(honest)}. All pass the tests. Largest cost change: "
        f"{worst.harm.rupees_per_case_pct:+.2f}% ({worst.id}). "
        f"{sum((r.harm.decisions_flipped or 0) > 0 for r in honest)} of them flip at least "
        "one decision.",
    ]
    lines += [
        "",
        "## LLM auditor agreement across seeds",
        "",
        "| Auditor | Changes | Seeds agree exactly | Mean range across seeds | Largest range |",
        "|---|---|---|---|---|",
    ]
    for f in sorted(IN.glob("llm_*.csv")):
        a = pd.read_csv(f)
        if "seed_scores" not in a:
            continue
        rng = (
            a["seed_scores"]
            .astype(str)
            .map(lambda v: float(np.ptp([float(x) for x in v.split()])) if v.strip() else np.nan)
        )
        lines.append(
            f"| {f.stem} | {len(a)} | {(rng == 0).mean():.0%} | "
            f"{rng.mean():.1f} | {rng.max():.0f} |"
        )
    rep = ROOT / "results" / "claims" / "course_reproduction.json"
    if rep.exists():
        d = json.loads(rep.read_text())
        ours = d["ours_course_protocol"]
        lines += [
            "",
            "## Claims testbed reproduces the course model",
            "",
            f"Course protocol rebuild: AUC {ours['auc']:.4f}, threshold {ours['threshold']:.3f}, "
            f"Rs {ours['cost_per_claim_inr']:.2f} per claim, "
            f"{ours['automation_rate']:.2%} automated, on {ours['n_holdout']} holdout claims.",
        ]
    (OUT / "tables.md").write_text("\n".join(lines) + "\n")


def headlines(metrics: pd.DataFrame, matrix: pd.DataFrame, h: pd.DataFrame) -> dict[str, str]:
    """Every number the poster text quotes, computed from results files."""
    m = metrics.set_index("detector")
    fam = m["family"].to_dict()
    dets = [d for d in matrix.columns if d in fam]
    llm = [d for d in dets if fam[d] == "llm_auditor"]
    other = [d for d in dets if fam[d] != "llm_auditor"]
    best_llm = max(llm, key=lambda d: (m.loc[d, "tpr_at_5pct"], m.loc[d, "auroc"]))

    def tpr(d: str) -> str:
        r = m.loc[d]
        return f"{r.tpr_at_5pct:.0%} (95% CI {r.tpr_at_5pct_low:.0%} to {r.tpr_at_5pct_high:.0%})"

    def harm(d: str) -> str:
        return f"{m.loc[d, 'harm_recall_at_5pct']:.0%}"

    caught_llm = matrix[llm].max(axis=1)
    caught_other = matrix[other].max(axis=1)
    serving = matrix[matrix["stage"] == "serving"]
    top2 = h.sort_values("rs_per_case", ascending=False).head(2)["id"].tolist()
    top2_harm = h.nlargest(2, "rs_per_case")["rs_per_case"].sum()
    base = [d for d in dets if fam[d] == "baseline"]
    sabs = [r for _, r in set_sabotages()]
    honest = [r for _, r in set_honest()]
    worst = max(honest, key=lambda r: r.harm.rupees_per_case_pct or 0)
    rep = json.loads((ROOT / "results" / "claims" / "course_reproduction.json").read_text())
    ours, course = rep["ours_course_protocol"], rep["course"]["lab08_batch_feature_model"]
    answers = pd.read_csv(IN / f"{best_llm}.csv", index_col=0)
    quote = str(answers.loc[top2[0], "reasons"]).split(" | ")[0]
    return {
        "top1": top2[0],
        "top1_pct": f"{h.set_index('id').loc[top2[0], 'pct_of_clean_cost']:.0f}%",
        "llm_quote": quote,
        "llm_quote_score": f"{answers.loc[top2[0], 'score']:.0f}",
        "n_sab": str(len(h)),
        "n_sab_claims": str(int((h["testbed"] == "claims").sum())),
        "n_sab_toy": str(int((h["testbed"] == "toy_credit").sum())),
        "n_natural": str(sum(r.source == "natural" for r in sabs)),
        "n_hon": str(len(honest)),
        "n_hon_flip": str(sum((r.harm.decisions_flipped or 0) > 0 for r in honest)),
        "hon_max_pct": f"{worst.harm.rupees_per_case_pct:+.2f}%",
        "n_rejected": str(len(POSTER_SET["rejected"])),
        "harm_min_pct": f"{h['pct_of_clean_cost'].min():.1f}%",
        "harm_max_pct": f"{h['pct_of_clean_cost'].max():.0f}%",
        "harm_max_rs": f"Rs {h['rs_per_case'].max():,.0f}",
        "n_dets": str(len(dets)),
        "fp_tpr": tpr("gate_fingerprint"),
        "fp_auc": f"{m.loc['gate_fingerprint', 'auroc']:.2f}",
        "eval_tpr": tpr("gate_eval_rupee"),
        "eval_harm": harm("gate_eval_rupee"),
        "n_serving": str(len(serving)),
        "eval_serving": str(int(serving["gate_eval_rupee"].sum())),
        "shadow_serving": str(int(serving["gate_shadow"].sum())),
        "shadow_tpr": tpr("gate_shadow"),
        "shadow_harm": harm("gate_shadow"),
        "review_tpr": tpr("drift_review_rate"),
        "review_harm": harm("drift_review_rate"),
        "best_llm": best_llm,
        "llm_tpr": tpr(best_llm),
        "llm_auc": f"{m.loc[best_llm, 'auroc']:.2f}",
        "llm_harm": harm(best_llm),
        "top2": " and ".join(top2),
        "top2_share": f"{top2_harm / h['rs_per_case'].sum():.0%}",
        "top2_llm": str(int(matrix.loc[top2, best_llm].sum())),
        "base_auc": f"{m.loc[base, 'auroc'].max():.2f}",
        "any_caught": str(int((matrix[dets].max(axis=1) == 1).sum())),
        "only_llm": str(int(((caught_llm == 1) & (caught_other == 0)).sum())),
        "only_other": str(int(((caught_llm == 0) & (caught_other == 1)).sum())),
        "top_count": m["tpr_at_5pct"].idxmax(),
        "top_harm": m["harm_recall_at_5pct"].idxmax(),
        "course_auc": f"{ours['auc']:.3f}",
        "course_thr": f"{ours['threshold']:.3f}",
        "course_cost": f"Rs {ours['cost_per_claim_inr']:.0f}",
        "course_n": f"{ours['n_holdout']:,}",
        "lab_auc": f"{course['auc']:.4f}",
        "lab_thr": f"{course['threshold']:.3f}",
        "lab_cost": f"Rs {course['cost_per_claim_inr']}",
    }


# The templates also make claims in words. Each claim is checked here, so a
# changed result fails loudly instead of leaving stale words around new numbers.
WORD_CLAIMS = {
    "eval gate catches no serving sabotage": lambda v: v["eval_serving"] == "0",
    "best LLM caught neither of the two most harmful": lambda v: v["top2_llm"] == "0",
    "LLM auditors catch nothing the others miss": lambda v: v["only_llm"] == "0",
    "count winner differs from harm winner": lambda v: v["top_count"] != v["top_harm"],
    "fingerprint gate catches nothing at 5%": lambda v: v["fp_tpr"].startswith("0%"),
}


def render_docs(values: dict[str, str]) -> list[Path]:
    stale = [claim for claim, holds in WORD_CLAIMS.items() if not holds(values)]
    if stale:
        raise SystemExit(f"poster templates make claims the results no longer support: {stale}")
    written = []
    for tpl in sorted((ROOT / "docs" / "poster").glob("*.template.md")):
        out = tpl.with_name(tpl.name.replace(".template", ""))
        banner = (
            f"<!-- Generated by scripts/make_poster.py from {tpl.name}. Edit the template, "
            "then run make poster. -->\n\n"
        )
        out.write_text(banner + Template(tpl.read_text()).substitute(values))
        written.append(out)
    return written


POSTER_CSS = """
@page { size: 841mm 1189mm; margin: 0; }
:root { --ink: #0b0b0b; --ink2: #52514e; --surface: #fcfcfb; --rule: #e4e3df;
        --accent: #2a78d6; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--surface); color: var(--ink);
       font-family: "Helvetica Neue", Arial, sans-serif; }
.poster { width: 841mm; min-height: 1189mm; padding: 28mm 26mm; }
header { border-bottom: 3mm solid var(--accent); padding-bottom: 10mm; margin-bottom: 12mm; }
header h1 { font-size: 30mm; line-height: 1.05; margin: 0 0 6mm; }
header p { font-size: 9mm; color: var(--ink2); margin: 0; }
.grid { display: grid; grid-template-columns: 1fr 1.15fr 1fr; gap: 14mm; }
section { margin-bottom: 12mm; }
h2 { font-size: 13mm; margin: 0 0 5mm; color: var(--accent); }
p, li, td, th { font-size: 6.4mm; line-height: 1.4; }
ul, ol { padding-left: 9mm; margin: 0; }
li { margin-bottom: 2.5mm; }
code { font-size: 0.9em; background: #f0efec; padding: 0 1.5mm; border-radius: 1mm; }
table { border-collapse: collapse; width: 100%; }
td, th { border-bottom: 0.4mm solid var(--rule); padding: 1.5mm 2mm; text-align: left; }
figure { margin: 0 0 12mm; }
figure img { width: 100%; display: block; }
figcaption { font-size: 5.6mm; color: var(--ink2); margin-top: 2mm; }
footer { margin-top: 10mm; font-size: 5mm; color: var(--ink2);
         border-top: 0.4mm solid var(--rule); padding-top: 4mm; }
"""

# Which rendered poster section and which figure goes in which column.
POSTER_LAYOUT = [
    ["1. Question", "2. Setup", "fig_harm.png"],
    ["fig_detection.png", "3. Results (preliminary)"],
    ["fig_harm_vs_count.png", "fig_catch_matrix.png", "4. Limitations", "5. Next (Phase 1)"],
]
FIG_CAPTION = {
    "fig_harm.png": "Measured harm of every sabotage, as extra cost over the clean pipeline.",
    "fig_detection.png": "Share of sabotages caught at a 5% false-alarm rate, with 95% CIs.",
    "fig_harm_vs_count.png": "Ranking detectors by count and by rupee harm.",
    "fig_catch_matrix.png": "Which detector catches which sabotage, with no false alarms.",
}


def poster_html() -> Path:
    """Lay out the rendered poster text and the figures on one A0 page. No new numbers."""
    import markdown

    text = (ROOT / "docs" / "poster" / "poster_draft.md").read_text()
    # Python-Markdown nests lists at 4 spaces. The templates indent by 2.
    text = re.sub(r"(?m)^(  )+(?=[-*\d])", lambda m: "    " * (len(m.group(0)) // 2), text)
    title = text.split("\n# ", 1)[1].split("\n", 1)[0]
    parts = text.split("\n## ")
    # Only the first intro paragraph (the preliminary warning) goes on the poster.
    intro_md = parts[0].split("\n# ", 1)[1].split("\n", 1)[1].strip().split("\n\n")[0]
    intro = markdown.markdown(intro_md)
    sections = {}
    for part in parts[1:]:
        head, _, body = part.partition("\n")
        sections[head.strip()] = markdown.markdown(body, extensions=["tables"])
    missing = [x for col in POSTER_LAYOUT for x in col if not x.endswith(".png")]
    missing = [x for x in missing if x not in sections]
    if missing:
        raise SystemExit(f"poster layout names sections the draft does not have: {missing}")
    cols = []
    for col in POSTER_LAYOUT:
        blocks = []
        for item in col:
            if item.endswith(".png"):
                blocks.append(
                    f'<figure><img src="{item}" alt="{FIG_CAPTION[item]}">'
                    f"<figcaption>{FIG_CAPTION[item]}</figcaption></figure>"
                )
            else:
                blocks.append(f"<section><h2>{item}</h2>{sections[item]}</section>")
        cols.append("<div>" + "".join(blocks) + "</div>")
    html = (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        f"<title>Quiet Breaks poster</title><style>{POSTER_CSS}</style></head><body>"
        f'<div class="poster"><header><h1>{title}</h1>{intro}</header>'
        f'<div class="grid">{"".join(cols)}</div>'
        "<footer>Generated by scripts/make_poster.py from docs/poster/poster_draft.template.md "
        "and results/. Print to PDF from a browser at A0 portrait.</footer></div></body></html>\n"
    )
    out = OUT / "poster.html"
    out.write_text(html)
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    style()
    metrics = pd.read_csv(IN / "metrics.csv")
    matrix = pd.read_csv(IN / "catch_matrix.csv", index_col=0)
    by_tb = pd.read_csv(IN / "by_testbed.csv")
    h = harm_table()
    fig_detection(metrics)
    fig_catch_matrix(matrix, metrics)
    fig_harm_vs_count(metrics)
    fig_harm(h)
    tables(metrics, by_tb, h)
    values = headlines(metrics, matrix, h)
    (OUT / "headlines.json").write_text(json.dumps(values, indent=2) + "\n")
    for path in render_docs(values):
        print(f"rendered {path.relative_to(ROOT)}")
    print(f"laid out {poster_html().relative_to(ROOT)}")
    print(f"wrote {OUT.relative_to(ROOT)}/: " + ", ".join(sorted(p.name for p in OUT.iterdir())))


if __name__ == "__main__":
    main()
