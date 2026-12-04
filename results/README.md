# Results

Outputs written by code. Gitignored except this file and the small summary
folders below, which the poster cites. Never edit these by hand. Rerun the
command instead.

| Path | Written by | Committed |
|---|---|---|
| `phase0/` (scores, metrics, by_testbed, catch_matrix, summary, LLM answers) | `make phase0` (`scripts/run_phase0.py`) and `make llm` | yes |
| `phase0_test/` (same, `test` split only) | `make phase0` | yes |
| `phase1_dev/`, `phase1_test/` (Phase 0 files plus `by_source.csv`, `harm_by_testbed.csv`, hybrids, and `report.md` tables) | `uv run python scripts/run_eval.py --set phase1`, then `scripts/report_phase1.py` (`--split dev` for dev) | yes |
| `phase1_*/stages.csv`, `families.csv`, `ranking.csv`, `analysis.json` (stage of detection, H1, H3) | `uv run python scripts/analyse_eval.py --set phase1 --split test` (and `--split dev`), before `report_phase1.py` | yes |
| `phase1x_dev/`, `phase1x_test/` (as phase1, on the extended set, with `scores.csv` committed as `scores.csv.gz`, plus `selfaudit.csv`: LLM auditor catch rate by the model that wrote the sabotage) | `run_eval.py --set phase1x`, `analyse_eval.py --set phase1x`, `report_phase1.py --set phase1x`, each with `--split dev` and `--split test` where it applies | yes |
| `cost/llm_cost.csv` (HPC auditor seconds and tokens per answer, local auditor seconds per change) | `uv run python scripts/cost_per_review.py` | yes |
| `cost/local_<detector>.csv` (wall seconds per local Ollama call) | `scripts/score_llm_local.py`, under `scripts/dev/gentle.sh --gpu --ollama MODEL` | yes, but depends on the machine |
| `cost/timing_<date>.csv` (gate, drift and pipeline seconds on one machine) | `scripts/dev/gentle.sh -- uv run python scripts/cost_per_review.py --time` | yes, but depends on the machine |
| `generation/<run>/` (`manifest.jsonl`, `prompts.sha256`, `answers.jsonl.gz`, `validity.csv`, `h4_rates.csv`) | `scripts/hpc/export_generation.py`, the HPC job, `scripts/import_generations.py`, `scripts/h4_natural_defects.py` | yes, raw prompts and answers excepted |
| `generation/promotion_log_<source>_<testbed>.csv` (one row per generated candidate) | `scripts/promote.py --source red_team` or `--source agent` | yes |
| `poster/` (figures, `tables.md`, `headlines.json`) | `make poster` (`scripts/make_poster.py`) | yes |
| `mutations/promotion_log_<testbed>[_dry].csv` (one row per mutation candidate: harm, tests, outcome) | `scripts/gen_mutants.py`, then `scripts/promote.py` | yes |
| `hpc/<job>/prompts.jsonl` (Phase 1 on: `prompts.jsonl.gz`) and `answers.jsonl` (HPC auditor prompts and raw answers) | `scripts/hpc/export_prompts.py`, the HPC job `scripts/hpc/run.sbatch`, then `scripts/hpc/import_answers.py`. For `*_x1`, `*_x2`: one job per `*_both` folder, then `scripts/hpc/split_answers.py` | yes |
| `hpc/jobs_<day>.psv` (sacct dump of a day's HPC jobs) | `sacct` on the login node (command in `scripts/hpc/job_hours.py`), summed by `uv run python scripts/hpc/job_hours.py` | yes |
| `claims/course_reproduction.json` | `uv run python scripts/reproduce_course.py` | yes |
| `runs/<testbed>/<key>/` (per-change run artifacts, cached by source hash) | `qb harm`, `make phase0` | no |
| `llm_local/<detector>_<set>.jsonl.gz` (the local Ollama auditor's cached answers for one set) | `uv run python scripts/local_answers.py export --set <set>`. `import` puts them back in `llm_cache/` | yes |
| `llm_cache/` (raw Ollama answers, cached by prompt hash) | `make llm` | no |
| `smoke/summary.json` | `make smoke` | no |
| `fingerprint/<testbed>.json` | `make fingerprint` | no |

Any number in a doc, README or the paper must point to a file here (or to a
tracked artifact produced the same way) and the command that wrote it.
