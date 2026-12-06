# Contributions

**Draft.** Built from the git history of `main` and the open pull requests on
5 December 2026, brought up to #49 the same night, and up to #59 on 6 December
(Sharma's coding agent, from `gh pr view`). Pull requests still open on 6 December
are marked open. "First written by" is the author of the commit that added the file
(`git log --diff-filter=A`). Many files had later work from both of us. Each of us
confirms or corrects this before demo day.

Both of us worked with coding agents. Every agent session is logged in
`docs/agent_log.md`, with what a person checked by hand (`CLAUDE.md` rule 1).

## Ajay Sharma

- **Plan review.** The v4 changes to the plan and their evidence
  (`docs/planning/agent_gate/CHANGES.md`).
- **The gate's core.** Agent runner, versions and cases (`agent.py`, `runner.py`,
  `version.py`, `cases.py`, `cases/build_cases.py`, `versions/make_versions.py`).
  L1 checks and the L3 verdict rule (`l1.py`, `l3.py`). Evaluation (`evaluate.py`).
  Candidate check 1 rules (`check1.py`). The oracle labeller (`oracle.py`). The
  trajectory detector. The contract test (`contract.py`). The statistics
  (`metrics/`).
- **Pre-registration.** `prereg.md`, `docs/architecture.md`, `docs/decisions.md`.
- **Simulation and HPC.** The verdict-rule simulation (`sim/verdict_sim.py`), the
  HPC job scripts (`scripts/hpc/`), and the HPC pilot (`reports/pilot/`).
- **The gate's own check.** `gate.py` and `gate.yaml`, as first written.
- **Machine safety.** `scripts/dev/gentle.sh`.
- **Agent red team results.** HPC job 20286 and its report (#37).
- **Settling the prereg.** The flags for the open items: check 1 rule, v0's oracle
  seeds, the repeat run (#40). The decision sheet and the dated Section 5 entry (#41).
  The case against presence k = 3 as the oracle's main rule (item 7). Registry replay
  with the run's check 1 rule (#45).
- **The scored run.** Its guarded job scripts and budget (#37), and the run sheet split
  across both accounts (#49).
- **The scored run, run and checked.** v0, h01, d01 to d04, d11, d12 and the repeat
  on Sharma's accounts. The cache checker (`cachecheck.py`), the merge of both
  accounts' caches, and the overnight rehearsal fixes and drills (#54). The run sheet
  as run (#52, open).
- **The scored results.** `make scored-reports` on the merged cache, the scorecard
  chart (`chart.py`), the fixes that keep pilot and scored files apart, and the docs'
  pending lines filled from the reports (#55, open).
- **Review and merge.** Reviewed and merged #30, #32 to #36, #38, #39, #42 to #44, #47
  and #53. The L1 reading in #42 was checked row by row by a coding agent at Sharma's request,
  a deviation recorded in `prereg.md` Section 5, item 5.

## Ajay Choudhary

- **The plan.** Wrote the plan (`docs/planning/agent_gate/agent_regression_gate.html`)
  and the poster.
- **Registry and author surface.** The registry with hash-chained events and replay
  (`registry.py`, `registry/agent.yaml`, `registry/requirements.yaml`). The inbox and
  tracker page (`inbox.py`). What a version serves and which kind of change it is
  (`surface.py`). The R1 and R2 tests.
- **Scoring and reporting.** The scorecard (`scorecard.py`), plan Section 6's bounds
  in `gate.py` and `gate.yaml`, and the evaluation report (`report.py`).
- **Red team against the gate.** `redteam.py` and `eval/redteam/gate_attacks.yaml`.
- **Drills and container.** The clean-clone, model-down, revert and container drills
  (`scripts/drill/`), `Dockerfile` and `make up`.
- **Handover pack.** `docs/adr/0001` to `0003`, `docs/limitations.md`,
  `docs/oncall.md`, `docs/demo_script.md`.
- **Red team against the agent.** Planted instructions with controls (#34).
- **The L1 hand-read.** The sheet and tally (#35) and the drafted reading (#42).
- **Settling the prereg.** The proposal for the open items (#36), Choudhary's column
  of the decision sheet, and the signatures (#47).
- **Closing the ledger-trust hole.** The harness's own record of action calls (#38).
- **Behaviour cases.** SAF-08, BHV-01 and BHV-02 (#39).
- **Demo Day.** The poster talk, Q&A prep and backup plan (#43), and the live
  dashboard (#44, `make demo`).
- **The scored run, run.** d05 to d10 and h02 to h05 on Choudhary's account (13,200
  trials), and the group read access that let both caches be merged.
- **After the scored run.** The wording of the check 1 reasons and the repeat row
  (#56, open). The dated `prereg.md` entry for the failed cost bound (#57, open). The
  Demo Day dashboard on the scored run, with its 3-minute script (#59, open, which
  replaces #58).
- **Review and merge.** Reviewed and approved #29, and reviewed and merged #31, #37,
  #40, #41, #45, #48 to #51 and #54. Reviewed #52 and #55.

## Together

- The case set freeze and its hash (`prereg.md`).
- The open items in `prereg.md` Section 3 and their decisions in Section 5, which
  both of us signed.
- Rehearsals and the demo.
