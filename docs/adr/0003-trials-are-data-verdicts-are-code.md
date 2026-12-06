# ADR 0003. Trials are cached data. Verdicts are replayed code.

- **Status.** Accepted.
- **Date.** 2026-12-05.
- **Deciders.** Ajay Sharma and Ajay Choudhary (plan v4, Sections 4 and 6).
- **Draft by.** Ajay Choudhary, with a coding agent (`docs/agent_log.md`).

## Context

A trial costs model time. A verdict costs arithmetic. If the two are mixed, every
change to the verdict rule, every audit and every demo costs a fresh model run, and
no two runs give the same verdict.

## Decision

- One trial is one (version, case, seed). The runner writes each trial once to
  `trials/<version>/<case>.jsonl` and never runs it again (`src/agentgate/runner.py`).
  The cache is data, too large for git (`.gitignore`).
- A trial that raised an exception is infrastructure, not behaviour. It goes to
  `<case>.errors.jsonl` and is run again on the next call.
- `make eval` reads only the cache and writes `reports/eval.json`. It runs no model.
  Every verdict is a pure function of cached trials and `prereg.md`'s rule.

## Consequences

Measured:

- **Replay is exact.** Running `evaluate` twice on the pilot cache gave
  byte-identical files (`prereg.md` Section 2, PILOT).
- **A fresh clone rebuilds every committed output that needs no trials, byte for
  byte, and the gate runs.** `make sim`, `make contract` and `make redteam-gate`
  match the committed files. `make eval` on an empty cache writes no verdicts, and
  `make gate` passes on notes only. Source: `reports/drill/clean_clone_*.txt`,
  written by `scripts/drill/clean_clone.sh`, with timings per step.
- **The model time sits in the cache, not in the verdict.** The times of v0's 1,200
  pilot trials sum to 11,620.5 seconds (`reports/pilot/eval.md`).

Measured against us:

- **A gate that passes on a clean clone says nothing about the agent.** With no
  trials, `make gate` runs only the L1 self-test and the case counts, and skips the
  rest with a note (see the clean-clone report). A reader must check the notes, not
  just "gate: pass".
- **The baseline is only as fresh as its batch.** The plan wants v0 re-run in the
  same batch as each version. The pilot ran v0 in an earlier job, and `prereg.md`
  states that deviation.

Measured on the scored run:

- **The evaluation's time on the full scored cache.** 5.07 s of wall time for
  `evaluate` with the signed check 1 rule, on an M4 Mac (`reports/scored_eval_time.txt`,
  which names the command). The plan says seconds.
- **Replaying the scored verdicts from the registry's events alone** (plan Section
  6b, T8). In a new registry, 17 of 17 scored verdicts replayed from the exported
  events and matched, and the hash chain verified (`reports/scored_replay.txt`).
  `registry replay` is also tested on synthetic trials: every verdict
  replays and matches, an edited verdict breaks the chain, and a forged chain still
  fails replay because the verdict no longer follows from its evidence
  (`tests/test_registry.py`). The pilot's `eval.json` predates the evidence fields, so
  its verdicts are skipped until `evaluate` is run again on the pilot cache.

## Alternatives rejected

- **Compute verdicts inside the run.** Every change to the rule would need new runs.
- **Keep only pass counts.** The ledger and the transcript are the evidence an
  author signs against. Counts alone cannot be re-graded when a grader bug is found.
