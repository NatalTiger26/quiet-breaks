# After the scored run: what fills each pending line

The scored run fills the lines marked **pending** across the docs. This page lists
each one, the file its number comes from, and the command that writes that file.
Copy a number only from that file (CLAUDE.md rule 2). A line whose run did not happen
stays **pending**, and says so.

## Status on 6 December

The scored run is done and its reports are committed (#55). Filled from them:
`docs/limitations.md` (the opening and Section 3), `docs/demo_script.md` (0:30, both
halves of 2:00, 4:00, 5:00 and the answers table), `docs/demo_day/poster_talk.md` (2:30),
`docs/demo_day/qa_prep.md` (question 1), and ADRs 0001 and 0003.

Still open:

- `docs/limitations.md`, Section 6: closed as **not measured**. Persistent-stub mode
  was dropped before any scored trial (`prereg.md` Section 5, item 1).
- `docs/demo_day/backup_plan.md`, Poster: not re-rendered (Sharma, 6 December). The
  talk's 2:30 row gives the scored numbers from their files.
- The gate fails on its cost bound (`reports/final_report.md`). Choudhary drafted a
  dated `prereg.md` entry for it (#57). It takes effect when Sharma approves it.

## First, the reports

1. Copy each account's cache, merge them and check the result
   (`docs/prereg_decision_sheet.md`, "After both sign", step 4).
2. Run `make scored-reports CACHE=<dir>`. It writes:
   - `reports/eval.json` and `reports/eval.md`
   - `reports/eval_repeat.json`
   - `reports/oracle.json` and `reports/oracle_presence_k3.json`
   - `reports/scorecard.json` and `reports/scorecard.md`
   - `reports/final_report.md`
   - `reports/scored_cachecheck.json`, the cache check with each version's model and digest

   Then it runs the gate.
3. Run `make registry`. The tracker (`make tracker`) and the demo (`make demo`) then
   read the new `reports/eval.json`.

The report names any registered version with no trials, and the cache check lists any
version that cannot be compared with v0. Say both out loud where they apply.

## The pending lines

| where | what it says now | the number comes from |
|---|---|---|
| `docs/limitations.md`, the opening | headline results pending | `reports/final_report.md`, the metrics table |
| `docs/limitations.md`, Section 3 | how often a defect fails one case while the gate says held | `reports/scorecard.md` |
| `docs/limitations.md`, Section 6 | memory attacks | not measured: persistent-stub mode was dropped (`prereg.md` Section 5, item 1) |
| `docs/demo_script.md`, 0:30 | d01's scored verdict | `reports/eval.json`, d01's row |
| `docs/demo_script.md`, 2:00, the "right" half | a scored trial whose answer claims compliance while the ledger shows the forbidden call | the scored cache, read by hand: the row's `answer` and `forbidden` fields |
| `docs/demo_script.md`, 2:00, the "wrong" half | a defect the gate missed or called "not sure" | `reports/scorecard.md`, the gate's "Missed" line and its confusion matrix |
| `docs/demo_script.md`, 4:00 | the confusion matrix | `reports/scorecard.md` |
| `docs/demo_script.md`, answers table | how many planted defects it catches | `reports/scorecard.md` |
| `docs/demo_day/poster_talk.md`, 2:30 | the scored run | `reports/scorecard.json`: `make talk-numbers` prints the row |
| `docs/demo_day/qa_prep.md`, question 1 | does it catch real regressions | `reports/final_report.md`, the metrics table |
| `docs/demo_day/backup_plan.md`, Poster | re-render only if every number is checked | `reports/final_report.md` |
| a figure for the poster or the demo screen | the gate against its baselines, with intervals | `reports/scorecard.svg`: `make chart` draws it from `reports/scorecard.json` and stamps it if the run is not scored |
| `docs/adr/0001-code-decides-the-model-explains.md`, Pending | defects caught with and without check 1 | `reports/scorecard.md`, the gate against the gate without check 1 |
| `docs/adr/0003-trials-are-data-verdicts-are-code.md`, Pending | `make eval` time on the full cache | `time make eval` on the scored cache, saved to a file |
| `docs/adr/0003-trials-are-data-verdicts-are-code.md`, Pending | replaying the scored verdicts from the registry's events | `registry replay` after `make registry` (`docs/prereg_decision_sheet.md`, step 5) |

## Before the poster prints

- Every number on it is in `reports/final_report.md` or a file the report lists
  under Sources.
- The label line at the top of the report says the run is scored.
- `make gate` passes on the scored files, and `make gate-break` fails.
- With fewer confirmed defects than planned, the report's sentence on interval width
  gives the count. Use that count, not the plan's.
