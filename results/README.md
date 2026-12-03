# Results

Outputs written by code. Gitignored except this file and the small summary
folders below, which the poster cites. Never edit these by hand. Rerun the
command instead.

| Path | Written by | Committed |
|---|---|---|
| `phase0/` (scores, metrics, by_testbed, catch_matrix, summary, LLM answers) | `make phase0` (`scripts/run_phase0.py`) and `make llm` | yes |
| `phase0_test/` (same, `test` split only) | `make phase0` | yes |
| `poster/` (figures, `tables.md`, `headlines.json`) | `make poster` (`scripts/make_poster.py`) | yes |
| `mutations/promotion_log_<testbed>[_dry].csv` (one row per mutation candidate: harm, tests, outcome) | `scripts/gen_mutants.py`, then `scripts/promote.py` | yes |
| `hpc/<job>/prompts.jsonl` and `answers.jsonl` (HPC auditor prompts and raw answers) | `scripts/hpc/export_prompts.py`, the HPC job `scripts/hpc/run.sbatch`, then `scripts/hpc/import_answers.py` | yes |
| `claims/course_reproduction.json` | `uv run python scripts/reproduce_course.py` | yes |
| `runs/<testbed>/<key>/` (per-change run artifacts, cached by source hash) | `qb harm`, `make phase0` | no |
| `llm_cache/` (raw Ollama answers, cached by prompt hash) | `make llm` | no |
| `smoke/summary.json` | `make smoke` | no |
| `fingerprint/<testbed>.json` | `make fingerprint` | no |

Any number in a doc, README or the paper must point to a file here (or to a
tracked artifact produced the same way) and the command that wrote it.
