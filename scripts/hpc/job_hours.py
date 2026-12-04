"""GPU-hours per job group from a saved sacct dump.

    # on the HPC login node:
    sacct -u $USER -S <day> -E <next day> -X -P \
        -o JobID,JobName,State,Start,Elapsed,ExitCode,AllocTRES%60 > jobs_<day>.psv
    # here, after copying the file to results/hpc/:
    uv run python scripts/hpc/job_hours.py results/hpc/jobs_<day>.psv

Counts only jobs that held a GPU. Groups jobs by name (smoke, auditor, generation).
"""

from __future__ import annotations

import sys

import pandas as pd


def seconds(elapsed: str) -> int:
    days, _, hms = elapsed.rpartition("-")
    h, m, s = (int(x) for x in hms.split(":"))
    return int(days or 0) * 86400 + h * 3600 + m * 60 + s


def main() -> None:
    df = pd.read_csv(sys.argv[1], sep="|", dtype=str).fillna("")
    df = df[df.AllocTRES.str.contains("gres/gpu=")]
    df["hours"] = df.Elapsed.map(seconds) / 3600
    df["group"] = df.JobName.str.extract(r"^qb-(smoke|aud|gen)")[0]
    out = df.groupby("group").agg(jobs=("JobID", "size"), gpu_hours=("hours", "sum"))
    out.loc["total"] = [len(df), df.hours.sum()]
    print(out.round(2).to_string())


if __name__ == "__main__":
    main()
