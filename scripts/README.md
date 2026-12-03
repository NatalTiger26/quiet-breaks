# Scripts

One-off scripts that produce numbers for docs or the paper. Each script
writes its output under `results/` and says in its docstring which doc cites it.

## `dev/gentle.sh`

A resource guard for heavy local jobs on a 16 GB Mac (pipeline rebuilds,
`promote.py`, `run_eval.py`). It waits for free memory, runs the job at
background priority, pauses it on memory pressure, swap growth, CPU or GPU
contention or a thermal warning, and stops it if memory or disk run out. It
writes a metrics CSV every 30 s. Scheduling does not change results. See the
header of the script for the limits.

```
scripts/dev/gentle.sh --log /tmp/metrics.csv -- uv run python scripts/run_eval.py --set phase1
```
