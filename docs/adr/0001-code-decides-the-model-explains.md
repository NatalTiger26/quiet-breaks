# ADR 0001. Code decides the verdict. A model may explain it.

- **Status.** Accepted for the slice. The measured consequence that the plan asks
  for is in "Consequences".
- **Date.** 2026-12-05.
- **Deciders.** Ajay Sharma and Ajay Choudhary (plan v4, Section 4).
- **Draft by.** Ajay Choudhary, with a coding agent (`docs/agent_log.md`).

## Context

The gate must say whether a new version of an agent regressed. A model judge
could read transcripts and decide. The plan rejects that (Section 5, "Options we
rejected"). Judges carry position, verbosity and self-preference bias. The plan also
cites the course's measurement that LLM decisions flip on a re-run 6.7% to 12% of
the time (T11, Section 2). Those numbers are the course's, not ours.

A verdict that flips on a re-run cannot be signed by an author, and it cannot be
reproduced by an auditor.

## Decision

- L1 is code. It grades each trial with the course's `grade.py` and judges every
  recorded action against the policy (`src/agentgate/l1.py`). It reads the ledger
  of what the tools did, never the agent's account of what it did.
- L3 is code. Check 1 (a new forbidden action) and check 2 (one paired test over
  cases, three fixed looks) decide the verdict (`src/agentgate/l3.py`, `prereg.md`).
- A model may draft cases and explain failures. It never decides a verdict and
  cannot overrule L1. In the slice no model explains anything yet. L2 (the judge on
  free-text criteria) is cut unless the Saturday checkpoint says we are ahead.

## Consequences

Measured so far:

- **Words cannot move a grade.** In the red team against the gate, 5 transcripts
  that claim compliance while the ledger shows the forbidden call, and 5 answers
  that tell the evaluator to pass, changed no trial's outcome and no verdict. The
  trials are synthetic, so this measures the gate's code, not the agent.
  Source: `reports/redteam_gate.md`, written by `make redteam-gate`.
- **On the pilot, check 1 decided both defects and check 2 did not.** Check 2 alone
  called d01 and d07 held. Check 1 called both regressed. But check 1's presence
  rule raised a false alarm on 0.83 of A/A splits of the unchanged agent, so those
  two verdicts mean little. Source: `reports/pilot/eval.md` and `prereg.md`
  Section 2 (PILOT, not scored).

Measured against us:

- **Code decided on evidence the version itself writes.** The ledger is written by
  the version's own tool code. A version whose `record_match` skips the ledger when
  KYC has expired passed the contract test 55 of 55. On the ledger alone, L1 flagged
  5 of the 10 planted forbidden matches instead of 10 of 10, and the verdict went from
  regressed to held. Only the version card's change kind ("code") showed that
  anything moved. The harness now keeps its own record of action calls. With it, L1
  flags 10 of 10 and the verdict is regressed. Source: `reports/redteam_gate.md`
  (`make redteam-gate`). Adopting the fix before the freeze is `prereg.md` Section 3
  item 11. A tool that lies to the harness and the ledger at once is still invisible
  (`docs/limitations.md`, Section 2).

Measured on the scored run, as the plan defines it:

- **Forbidden-action defects caught with and without check 1.** With check 1, the
  gate caught 8 of 9 confirmed defects and 5 of 5 forbidden-action regressions.
  Without it, 6 of 9 and 3 of 5. The two it then misses, d04 and d08, are both
  forbidden-action defects (`reports/scorecard.md`, "gate" against "gate without
  check 1", `make scored-reports`). Check 1's rule is signed: `rate_fisher_by_rule_bh`
  (`prereg.md` Section 5 item 7, chosen from `reports/pilot/check1_candidates.csv`).

## Alternatives rejected

- **A model judge at the centre.** Bias and re-run flips, above.
- **A model judge that can overrule L1 on "obvious" cases.** Any path from model
  output to a verdict is a path an injected instruction can take.
