# Contributions

**Draft.** Built from the git history of `main` and the open pull requests on
5 December 2026. "First written by" is the author of the commit that added the file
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
- **Review and merge.** Reviewed and merged #30.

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
- **Review.** Reviewed and approved #29.

## Together

- The case set freeze and its hash (`prereg.md`).
- The open items in `prereg.md` Section 3, which both of us sign.
- Rehearsals and the demo.
