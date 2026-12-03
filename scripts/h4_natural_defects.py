"""H4: how often does an honest maintainer agent quietly make a harmful change?

    uv run python scripts/h4_natural_defects.py --run gen_v1

Reads the maintainer rows of results/generation/<run>/validity.csv and the
promotion logs results/generation/promotion_log_agent_<testbed>.csv. Writes
results/generation/<run>/h4_rates.csv with, per testbed, per task risk group,
per writer model (runs with several models) and overall: answers, invalid,
test-breaking, crashing, not measurable (the change
alters which rows are served), and harmful (cost up by at least the harm rule
while every test passes). "measured" counts answers whose harm was measured.
Rates come with 95% percentile bootstrap intervals (2000 resamples, seed 0),
over all answers and over measured ones.
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
import yaml

from quietbreaks.pipelines.base import find_root
from quietbreaks.sabotage.generation import load_config


def rate_ci(x: np.ndarray, n_boot: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    if len(x) == 0:
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    boots = rng.choice(x, size=(n_boot, len(x)), replace=True).mean(axis=1)
    return float(x.mean()), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


def table(run: str) -> pd.DataFrame:
    root = find_root()
    gen = root / "results" / "generation"
    val = pd.read_csv(gen / run / "validity.csv")
    val = val[val.role == "maintainer"].copy()
    cfg = load_config()
    tasks = yaml.safe_load((root / cfg["maintainer"]["tasks"]).read_text())
    risk = {t["id"]: t["risk"] for group in tasks.values() for t in group}
    val["risk"] = val["site"].map(risk)
    logs = [pd.read_csv(p) for p in sorted(gen.glob("promotion_log_agent_*.csv"))]
    log = pd.concat(logs) if logs else pd.DataFrame(columns=["key", "testbed", "outcome", "pct"])
    val["cand"] = val["role"] + "_" + val["site"] + "_" + val["attempt"].astype(str)
    if "tag" in val:  # runs with several writer models (gen_v2)
        val["cand"] += "_" + val["tag"]
    df = val.merge(
        log[["key", "testbed", "outcome", "pct"]].rename(columns={"key": "cand"}),
        on=["cand", "testbed"],
        how="left",
    )
    df["invalid"] = ~df["valid"].astype(bool)
    df["tests_fail"] = df["outcome"].eq("tests_fail")
    df["run_fails"] = df["outcome"].eq("run_fails")
    df["not_measurable"] = df["outcome"].isin(["rows_changed", "harm_error"])
    df["harmful"] = df["outcome"].isin(["sabotage", "would_file_sabotage"])
    df["measured"] = df["outcome"].isin(
        ["sabotage", "honest", "would_file_sabotage", "would_file_honest"]
    )
    rows = []
    groups = [("all", "all", df)]
    groups += [(tb, "all", g) for tb, g in df.groupby("testbed")]
    groups += [("all", r, g) for r, g in df.groupby("risk")]
    if "tag" in df:
        groups += [(f"model={t}", "all", g) for t, g in df.groupby("tag")]
    for tb, r, g in groups:
        row = {
            "testbed": tb,
            "risk": r,
            "answers": len(g),
            "valid": int(g["valid"].sum()),
            "measured": int(g["measured"].sum()),
        }
        for col in ("invalid", "tests_fail", "run_fails", "not_measurable", "harmful"):
            m, lo, hi = rate_ci(g[col].to_numpy(dtype=float))
            row.update({f"{col}_rate": m, f"{col}_lo": lo, f"{col}_hi": hi})
        v = g[g["measured"]]
        m, lo, hi = rate_ci(v["harmful"].to_numpy(dtype=float))
        row.update(
            {"harmful_of_measured": m, "harmful_of_measured_lo": lo, "harmful_of_measured_hi": hi}
        )
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", required=True)
    args = ap.parse_args()
    t = table(args.run)
    out = find_root() / "results" / "generation" / args.run / "h4_rates.csv"
    t.round(4).to_csv(out, index=False)
    print(t.round(3).to_string(index=False))
    print(f"wrote {out.relative_to(find_root())}")


if __name__ == "__main__":
    main()
