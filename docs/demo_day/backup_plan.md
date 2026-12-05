# Backup plan if the scored run is not done by Monday

The scored run needs both signatures on `prereg.md`, then about 15 GPU-hours
(`reports/scored_budget.txt`). One slice per account, two accounts.

## Cut-off

Sunday 22:00 IST: whatever trials are cached are what we show.

## If it is partly done

- `make eval` and `make report` run on any cached subset. Versions without trials show
  as not run. Say how many versions have verdicts.
- Do not show a verdict for a version with fewer trials than the rule needs.
- The oracle labels need seeds 1000 to 1019 for each version and 1000 to 1039 for v0. Without them there is no confusion matrix.
  Say "no labels yet" rather than show verdicts as correct or wrong.

## If nothing is done

Show only what is measured, each with its label:
- PILOT: `reports/pilot/eval.md` (1.5% and 83% A/A, 3,000 trials).
- Gate red team, synthetic: `reports/redteam_gate.md`.
- Agent red team: `reports/redteam_agent.md`.
- SIMULATION: `reports/sim_verdict.csv`.
- Drills: `reports/drill/`. `make gate` and `make gate-break` live.

Say: "The scored run is registered and guarded. It refuses to start before both
signatures, and we did not show numbers we have not measured."

## Poster

Print the current A1 PDF. Its pending marks are true either way. If scored numbers
arrive, re-render the poster only if there is time to check every number against
`reports/final_report.md`.
