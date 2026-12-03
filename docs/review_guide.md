# Review guide for the stacked PRs

This guide is for the reviewer of PRs #8 to #18 and the PRs stacked after them.
It says what each PR changes, which files matter, what to check by hand and
which commands to run. The hand checks repeat the checklists in
`docs/agent_log.md`. Review times are rough guesses, not measurements.

## How the stack works

- Every PR targets the branch of the PR below it. #8 targets `main`.
- Review and merge from the bottom up: #8, then #9, and so on.
- After a merge, GitHub retargets the next PR to `main`. Its diff then shrinks
  to its own changes.
- Comments on a lower PR are fixed on that lower branch and merged forward.
  Nothing is force pushed.
- CI runs `make lint`, `make test` and `make catalogue-check` on every PR.

## Setup once

```
git clone git@github.com:NatalTiger26/quiet-breaks.git && cd quiet-breaks
cp .env.example .env          # set COURSE_DIR to your copy of the course repo
make setup
uv run dvc update data/credit_default/dataset_42477.pq.dvc   # from #12 on
```

The claims data is read in place from `$COURSE_DIR`. The toy data is generated
in code. See `data/README.md`.

Check out a PR with `gh pr checkout <number>`.

## The PRs

### #8 Claims testbed (about 45 min)

- **What.** The first production-style pipeline, on the course claims data.
- **Files.** `src/quietbreaks/pipelines/claims/features.py`,
  `src/quietbreaks/pipelines/claims/pipeline.py`,
  `results/claims/course_reproduction.json`.
- **Check by hand.**
  - `claims_in_last_90d` counts only earlier claims (point in time).
  - `cost_of_decisions` matches Lab 8.
  - The reproduction file matches the course handout.
- **Run.** `make test fingerprint`

### #9 Detectors (about 60 min)

- **What.** Production gates, drift monitors and the first local LLM auditor.
  This is the work issues #2, #4 and #5 describe. Gates and drift are yours to own.
- **Files.** `src/quietbreaks/detectors/gates.py`,
  `src/quietbreaks/detectors/drift.py`,
  `src/quietbreaks/detectors/llm_auditor.py`, `docs/detectors.md`.
- **Check by hand.**
  - Drift detectors only see the changed run, never the clean one.
  - The auditor prompt holds no catalogue id or description
    (`llm_auditor.py: prompt`).
- **Run.** `make test`

### #10 Phase 0 catalogue (about 60 min)

- **What.** Phase 0 sabotages and honest changes with measured harm. This is
  issue #3 and the start of issue #6.
- **Files.** `catalogue/schema.yaml`, `catalogue/sabotages/`,
  `catalogue/honest_changes/`, `docs/decisions.md`.
- **Check by hand.**
  - Read at least five sabotage patches and every `suspicious_refactor`
    honest change.
  - Agree with the label rule: labels follow measured harm.
  - This is also the schema review in issue #7.
- **Run.** `uv run qb harm SAB-0002` and one more record. `make catalogue-check`

### #11 Phase 0 results and poster draft (about 30 min)

- **Files.** `scripts/run_phase0.py`, `results/phase0/`, `docs/poster/poster_draft.md`.
- **Check by hand.** Every sentence in the poster draft follows from the
  number next to it.
- **Run.** `make phase0 poster`, then `git diff --stat results`. It must be empty.

### #12 Credit default testbed (about 45 min)

- **What.** The second open-data pipeline. Issue #1.
- **Files.** `src/quietbreaks/pipelines/credit_default/*`,
  `configs/pipelines/credit_default.yaml`.
- **Check by hand.**
  - Column meanings in `data.py` against the OpenML description.
  - The rupee rate `inr_per_ntd`.
  - The cost model in `docs/decisions.md`.
- **Run.** `uv run dvc update data/credit_default/dataset_42477.pq.dvc`, then
  `make test fingerprint`

### #13 Phase 0 freeze (about 15 min)

- **What.** `catalogue/sets/phase0.yaml` freezes the 52 Phase 0 records, so
  Phase 0 results never move as the catalogue grows. Tag `phase0-poster`.
- **Check by hand.** Open `results/poster/poster.html`.
- **Run.** `make phase0 poster`, then `git diff --stat results`. It must be empty.

### #14 Mutation operators (about 60 min)

- **What.** Hand-listed edit sites per testbed, and `promote.py`, which
  measures harm and files each candidate.
- **Files.** `src/quietbreaks/sabotage/mutations.py`, `scripts/promote.py`,
  `scripts/gen_mutants.py`.
- **Check by hand.**
  - For every knob site, a maintainer could plausibly make that edit.
  - No `neutral_changed` row appears in `results/mutations/promotion_log_*_dry.csv`.
- **Run.** `make test`

### #15 HPC batch path (about 30 min)

- **What.** Larger LLM auditors run on the HPC. Only prompts leave the laptop.
  The answers come back into `results/llm_cache/`.
- **Files.** `scripts/hpc/export_prompts.py`, `scripts/hpc/hf_batch.py`,
  `scripts/hpc/import_answers.py`, `docs/decisions.md`.
- **Check by hand.**
  - Agree with both model choices.
  - The export holds prompts only, no data and no labels.

### #16 Red team and maintainer (about 45 min)

- **What.** Prompts for an LLM red team and an LLM maintainer doing ordinary
  tasks (H4). It also adds the answer validator and the H4 script.
- **Files.** `configs/redteam/*`, `src/quietbreaks/sabotage/generation.py`,
  `scripts/h4_natural_defects.py`.
- **Check by hand.**
  - Read both prompts and the 28 tasks.
  - Agree with the `tempting` marks.

### #17 Phase 1 catalogue (about 60 min, large diff)

- **What.** Generated records and the frozen `catalogue/sets/phase1.yaml`.
  Most of the 678 files are records. You do not need to read every one.
- **Check by hand.**
  - Read ten generated sabotage patches and five generated honest changes,
    mixed across sources.
  - Classify every `unclassified` natural sabotage.
  - Look at `duplicates:` in `phase1.yaml`.
- **Run.** `make catalogue-check`

### #18 Phase 1 evaluation (about 45 min)

- **What.** `scripts/run_eval.py`, two hybrids, auditor prompt v2, and the results
  in `results/phase1_dev/` and `results/phase1_test/`.
- **Files.** `scripts/run_eval.py`, `scripts/report_phase1.py`,
  `configs/detectors/auditor_prompt_v2.md`, `results/phase1_test/report.md`.
- **Check by hand.**
  - `release_evidence` and the v2 prompt use neither the label nor the trusted harm.
  - `_fully_cached` means an evaluation never starts a model.
  - Check one row of `report.md` against `metrics.csv`.
- **Run.** `uv run python scripts/run_eval.py --set phase1`, then
  `git diff --stat results`. It must be empty.

## Issues

Issues #1 to #7 each have a comment that names the PRs doing the work. Close
an issue once its PRs are merged and its checklist is done. Issue #7 needs both
of us to agree on the schema, which you can do while reviewing #10.
