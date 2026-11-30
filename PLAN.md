# Plan

## Phases and gates

| Phase | Weeks | Output | Gate |
|---|---|---|---|
| 0 | 1 | One pipeline, 5 sabotages, one LLM auditor, existing gates | If every detector catches all 5, sabotages are too easy and must get subtler. If none catches most, that gap is the headline. |
| 1 | 2 to 4 | 3 pipelines, 30+ sabotages each, 100+ honest changes, full detector suite | Every sabotage verified to cause measured harm |
| 2 | 5 to 7 | Agent testbed, red-team agents, natural-defect study, hybrids | Shortcut baselines reported |
| 3 | 8 to 10 | Paper draft, demo, released benchmark | |

Dates are set as GitHub milestones.

## Owners

- **Ajay Sharma:** pipelines, agent testbed, LLM auditors, red-team agents, statistics.
- **Ajay Choudhary:** monitoring stage, statistical drift and anomaly detectors, production gates.
- **Both:** the sabotage catalogue and the paper.

## Phase 0 tasks

| Task | Owner |
|---|---|
| Move the toy pipeline to a real open dataset | Ajay Sharma |
| First LLM auditor, local model through Ollama | Ajay Sharma |
| 5 sabotages with measured harm | Ajay Sharma |
| Wire the course's production gates as detectors | Ajay Choudhary |
| First statistical drift detector | Ajay Choudhary |
| Start the honest-change set | Ajay Choudhary |
| Review the sabotage schema | Both |

## Weekly routine

- A three-line async update: done, next, blocked.
- Two short syncs a week.
- A gate review at the end of each phase, against the table above.

## Cut order if behind

Cut in this order:

1. Hybrid detectors.
2. Agent testbed beyond 10 sabotages.
3. The fourth pipeline.
4. Red-team agents. Fall back to mutation operators.

## Never cut

- Honest changes.
- Harm verification.
- Shortcut baselines.
- Confidence intervals.

## Possible extensions

Only if time allows. No code until the team decides to start one.

- **ProdGym.** Turn the catalogue into hardened RL environments and train a small agent.
- **Monitorability under RL.** Test whether training against monitors hides hacking.
