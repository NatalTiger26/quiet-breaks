# Demo Day plan (suggestion, for review)

Status: **draft for discussion.** Ajay Sharma proposed it on 2026-12-04 with an agent.
Ajay Choudhary reviews it and adds to it. The final version is what this PR
contains when it merges.

**Read first:** `docs/project_assessment.md`, the agent's view of the project's strengths, weak points and goal.

**How to give feedback.**
- Comment on any line of this PR.
- Or push commits to this branch (`as/demo-day-plan`).
- The open questions are at the end. Answer them in the PR, or edit this file.

## Deadlines

| When | What |
|---|---|
| Sat 5 Dec, 10:00 | Poster content final |
| Sat 5 Dec, 12:00 | Poster submitted |
| Sun 6 Dec, 22:00 | Results, figures and slides frozen |
| Mon 7 Dec | Demo Day talk (Lab 21, per the course's `labs/lab22/OVERVIEW.md`) |

## The goal

> By Monday, say in rupees and with confidence intervals how much quiet
> sabotage each stage of a real release process stops, and how much still
> reaches production.

Every result we show should serve this sentence.
- Harm is always measured on traffic that no detector saw.
- The poster sets up the question, the system and the method.
- The talk answers the question.

## The idea: a gauntlet for quiet breaks

A quiet break is a code change that passes every existing test and still makes
a model's decisions cost more. A real team has several chances to catch it
before customers pay. We send every change through the same checks a
production ML team would run, and record where each one is caught.

```
change passes all tests
  -> pre-merge   code review       LLM auditors read the diff, no-code baselines as a floor
  -> CI          offline gates     prediction fingerprint, rupee eval gate (Labs 8, 12)
  -> canary      live comparison   train/serve skew, shadow deployment (Labs 11, 12)
  -> production  monitors          feature and score drift, review rate, calibration (Lab 13)
  -> leak        harm that gets through, priced on future traffic
```

This drawing is the poster's centre figure. In the talk it comes back with
numbers at each stage: the share caught, false alarms, rupees stopped, and what
leaks.

## Four questions

| | Question | Hypothesis | What we measure | Output | Owner |
|---|---|---|---|---|---|
| Q1 | Who catches quiet breaks? | H1: code review and gates catch different breaks and work best together | Catch rate at 5% false alarms per detector and family, with CIs. Overlap between families. | F2, F5 | AS |
| Q2 | Where in the release are they caught, and what leaks? | H2: production monitors catch breaks that pass review and CI | Earliest stage that flags each break. Cumulative catch, false alarms and rupees stopped per stage. Rupees that reach production. | F1 (headline) | AS (funnel), AC (what monitors add) |
| Q3 | Does how we measure change who wins? | H3: ranking by rupees gives a different winner than ranking by count. Plus the review finding: pricing harm on the data a gate checks makes that gate look perfect. | Rank by count against rank by rupees. Labels on test rows against labels on future traffic. What data each detector reads. | F3, T1, T2 | AS (F3, T1), AC (T2) |
| Q4 | Do honest agents break things too? | H4: agents doing ordinary maintenance introduce harm at a measurable rate, more on tempting tasks | Share of maintainer answers that cause harm, by writer model and task type, with CIs. Recomputed on future traffic. | F6 | AS |

## What we contribute

1. **A benchmark of quiet breaks.**
   - Three rupee-priced pipelines.
   - Changes that pass every test and still cause harm, next to honest changes that look similar.
   - The changes come from four sources: us, mutation operators, red-team agents, and honest agents that broke something by accident.
2. **A head-to-head at the right stage.** LLM reviewers, the course's production gates and drift monitors. Each one runs where a real team would run it. Each is scored at fixed false-alarm rates and in rupees.
3. **A protocol that cannot grade itself.**
   - Harm is priced on future traffic that no detector sees.
   - The cost function used is one the change cannot edit.
   - We show how much this changes the answer.

## How harm on future traffic works

This comes from the review on #11.

- **The change.** Every pipeline run now also serves rows that no gate, monitor or auditor sees.
  - claims: months 14 to 23. The testbed itself never loads past month 13.
  - toy_credit: a second loan book from the same generator, with another seed.
  - credit_default: none. The data has no later period, so it stays on test rows and keeps the same-data caveat.
- **Where the rows are chosen.** `quietbreaks.sabotage.harm` picks them, not testbed code a patch could edit.
- **How harm is priced.** `future_harm()` uses the clean run's rows and cost function, like `trusted_costs`.
- **Labels.** The catalogue rule is applied to the future harm, so some records may change kind. `scripts/future_harm.py` writes `results/harm_future/<set>.csv`.
- **Evaluation.** `scripts/run_eval.py --harm future` evaluates on those labels and writes `results/<set>_future_<split>/`.
- **Detectors.** Gates, monitors and LLM prompts are unchanged. Their scores and the cached HPC answers stay valid.
- **Status.**
  - Code and tests are on branch `as/harm-unseen`. Its PR is not open yet.
  - A check showed every existing run output stays byte-identical.
  - The cache rebuild is running under the resource guard.

## The poster (A0 portrait, three columns)

Read left to right: problem, system, questions. `make poster` fills every number
from results files.

| Column 1: problem | Column 2: system | Column 3: questions |
|---|---|---|
| **P1 The problem.** Coding agents maintain ML systems. The T6 lecture example: three agents pass the same 15 tests and defects remain. | **P4 The gauntlet** (centre figure, spans two columns at the top) | |
| **P2 Anatomy of a quiet break.** One real catalogue sabotage: a short diff, tests green, rupees lost, which checks flag it. | **P5 The benchmark.** Pipelines, a grid of breaks by source and pipeline stage, the honest changes, the harm rule. | **P7 Four questions.** Q1 to Q4, each with its hypothesis and the figure it will get. |
| **P3 Why it is hard.** Honest changes flip decisions too. False alarms cost Rs 500 reviews. | **P6 Measuring harm honestly.** Future traffic, a cost function the change cannot edit, thresholds from honest changes only, bootstrap CIs. | **P8 First evidence (marked preliminary).** T1 labels on test rows against future traffic. F6 honest-agent harm rate. Detector numbers only if future harm is reviewed by 09:30. |

Under all three columns: **P9 Monday's answer, limits and next steps.**

| Panel | Ready by | Owner |
|---|---|---|
| P1, P3, P7, P9 | Text only, tonight | AS |
| P2 | Tonight, picked and checked by hand | AC |
| P4, P5 | Tonight | AS |
| P6, P8 | After the cache rebuild, tonight | AS, reviewed by AC |

## What the talk shows on Monday

| # | Figure or table | Question | Takeaway it must support | Source file |
|---|---|---|---|---|
| F1 | The gauntlet with numbers: caught, false alarms, rupees stopped per stage, and the leak | Q2 | Where quiet breaks get caught and how much gets through | `stages.csv` |
| F2 | Catch rate at 5% false alarms by detector, grouped by family, with CIs | Q1 | Which family catches the most | `metrics.csv` |
| F3 | Share caught by count against share of rupees caught | Q3 | Whether rupees change the winner | `ranking.csv` |
| F5 | Catches unique to each family, and their union | Q1 | Whether families complement each other | `families.csv` |
| F6 | Honest-agent harm rate, tempting against plain tasks | Q4 | How often agents break things without trying | `h4_rates.csv` |
| T1 | Labels on test rows against labels on future traffic | Q3 | How much the measurement choice matters | `results/harm_future/phase1x.csv` |
| T2 | Which data each detector reads, and its overlap with harm | Q3 | Which numbers to trust | AC |
| Demo | One sabotage live: tests green, rupees lost, the gate flags it, and the LLM reviewer's own words | all | What a quiet break looks like | catalogue and cached answers |

**Definition of done for each figure.**
- It comes out of one command from committed files.
- It has confidence intervals and a one-line takeaway.
- Both of us have checked it by hand.
- Takeaways are written after the numbers are seen, never before.

## Who does what, and when

| When | AS (with agent) | AC | Done means |
|---|---|---|---|
| Fri night, until 01:00 | The rebuild finishes. Check existing results are unchanged. Make T1 and run the first future-harm evaluation. Open the `as/harm-unseen` PR. | Pick 2 or 3 candidate sabotages for P2. Check them by hand with `uv run qb harm SAB-...`. | T1 exists |
| Fri night, 01:00 to 04:00 | Gauntlet figure (P4) and benchmark grid (P5). Poster generator and text for P1 to P9. | Review the future-harm PR. Start T2. | Poster draft v1 builds with one command |
| Sat 08:00 to 10:00 | Both: read the draft panel by panel, decide P8, check every number against the generated tables | | Content final |
| Sat 10:00 to 12:00 | Layout, A0 PDF, submit | Final read | Submitted |
| Sat afternoon | Freeze the future-harm evaluation. F1, F2, F3, F5. H4 on future traffic (F6). Dev against test check. | H2: what production monitors add (feeds F1). Finish T2. | All figures from files |
| Sat evening | Slides built from the same files. Demo script. | Check every figure by hand. Write the takeaways with AS. | Slides v1 |
| Sunday | Both: dry run, fixes, second dry run. Freeze at 22:00. | | Talk ready |

## Scope

**Already built and kept.** All of it is merged in #8 to #26.
- 3 pipelines.
- The `phase1x` catalogue set.
- 18 detectors and 2 hybrids.
- The HPC path with cached LLM answers.
- Evaluation of stages, overlap, ranking, cost and honest-agent rates, with bootstrap CIs.
- The review fixes.

**Future work.** Named on P9, not built before Monday.
- Agent testbed from Labs 16 and 17 and the insurance pack.
- A red team that is told which gates run.
- Prompt v2 without the offline-cost line. Needs HPC time and a go.
- A monitoring stage, and sabotages of the monitors.
- Human-written honest changes.
- Future data for credit_default.

**Limits we state openly.**
- credit_default stays on test rows, with the same-data caveat.
- Many changes were written by one family of agent.
- The claims operating point reviews almost every claim, so harm there concentrates in threshold changes.

## Rules that still hold

- Every number comes from a script and a file.
- Nothing is tuned on `test`.
- Heavy local jobs run one at a time under `scripts/dev/gentle.sh`.
- Course files stay out of git.

## Open questions for Ajay Choudhary

1. **Stage mapping.** Is each detector at the right release stage in the gauntlet? Gates and monitors are your area.
2. **Calibration monitor.** It reads test labels. Should it stay at the production stage (outcomes arrive late), or be flagged in T2?
3. **H2.** What analysis would convince you that monitors add something? An example: breaks caught only by production monitors, and their rupees.
4. **P2 example.** Which sabotage makes the clearest single example?
5. **credit_default.** Report it separately on test rows, or leave it out of the headline?
6. **Your additions.** Is there anything you want in by Sunday that is missing here, or anything you would cut?
