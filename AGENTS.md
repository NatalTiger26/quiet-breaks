# Working rules for coding agents in this repo

This file is mirrored in `AGENTS.md`. Keep the two identical.

## Project in one paragraph

The **agent regression gate** reads AI agents and never writes them. For each new
version of an agent (a prompt edit, a tool change, a model upgrade), it runs the
affected test cases several times against stubbed tools, beside the old version.
Code decides whether the version regressed, held, improved or cannot yet be told
apart, and the verdict goes to the author with the transcripts and the ledger as
evidence. A local model may draft and explain. It never decides. The capstone runs
the gate on the finance agent from course Labs 16 and 17. The plan is
`docs/planning/agent_gate/agent_regression_gate.html` (v4). The pre-registration is
`prereg.md`. Quiet Breaks, the study before this, is archived (`archive/README.md`).

## Rules

1. **Explainable code.** Every line a coding agent generates must be
   explainable and defensible by a human on the team. Log every agent session
   in `docs/agent_log.md`: date, agent, task, files touched, and what a human
   verified by hand.
2. **No number, no claim.** Every number we report in a doc, README, poster or
   slide must come from a script in this repo and an output file it wrote.
   Cite the file and the command. Never type a result by hand. Numbers quoted
   from other work are allowed only with a citation, and must read as theirs.
   Simulated numbers are labelled as simulation.
3. **Python 3.12 with uv.** Use `uv add`, `uv sync`, `uv run`. Never use bare
   `pip install` (except inside an HPC venv). Everything is pinned in `uv.lock`.
4. **Machine.** Apple Silicon M4, 16 GB. Heavy local work runs only through
   `scripts/dev/gentle.sh`. Agent trials with gemma4 run on the HPC. Set
   `OLLAMA_NO_CLOUD=1` in every sealed run.
5. **Reproducibility.** Every trial is cached by (version, case, seed). Verdicts
   are pure functions of cached trials, so `make eval` replays them exactly.
   Every number records the case-set hash, the version card and the model.
6. **Course files.** The files under `packs/` and `labs/` are copied byte for
   byte from the course (`PROVENANCE.md`). Never edit them. Ask before adding
   another course file.
7. **Secrets.** Never commit `.env`, keys or tokens. Only `.env.example`.
8. **Agents are read, never written.** A planted defect exists only as a patch,
   applied to a temporary copy of the agent bundle
   (`agentgate.version.build_version`). Never patch the working tree.
9. **Pre-registration.** The label rules, the verdict rule, the slices, δ, the
   error budget, the case-set hash and the defect order are fixed in
   `prereg.md` before any scored trial. Pilot trials are labelled as pilot.
10. **Doc style.** Short direct sentences. No semicolons. No em dashes.
    Keep established results, our hypotheses, and speculation clearly apart.
11. **Workflow.** All work goes through a branch and a pull request into
    `main`. Every pull request needs one approving review from the other
    team member. CI must pass.

## Commands

```
make setup      # uv sync + pre-commit hooks
make test       # pytest (fake model, no LLM calls)
make lint       # ruff
make sim        # simulate the verdict rule: reports/sim_verdict.csv
make contract   # the Lab 16 contract test against the finance server
make eval       # replay cached trials into verdicts: reports/eval.json
make check1     # candidate check 1 rules, unchanged-agent trials only
make oracle RULE=<rule>  # oracle labels: reports/oracle.json (rule from prereg item 7)
make scorecard  # detectors against the oracle: confusion matrix, rates, intervals
make report     # the evaluation report, every number from a file: reports/final_report.md
make scored-reports CACHE=<dir>  # after the scored run: every report with prereg items 7 and 13, then the gate
make gate       # check reports/eval.json and the oracle's labels against gate.yaml
make gate-break # the same gate with the expired-KYC rule switched off: must fail
make registry   # agent, requirements, cases, versions and verdicts, hash-chained events
make tracker    # the author's tracker page: reports/tracker.html
make demo       # the Demo Day dashboard, offline, no model: docs/demo.md
make talk-numbers  # the poster talk's numbers, each recomputed from its file
make chart     # the scorecard as a figure, from reports/scorecard.json: reports/scorecard.svg
make redteam-gate  # attacks on the gate's code, no model: reports/redteam_gate.md
make redteam-agent # instructions planted in tool outputs, v0 and d07: needs the model (HPC)
make redteam-agent-score  # score cached red-team trials, no model: reports/redteam_agent.md
make l1-sheet   # sample 20 L1 failures from $GATE_TRIALS to read by hand: reports/l1_read/
make l1-tally   # count the grader mistakes in the filled sheet: reports/l1_read/tally.md
make drill     # clean-clone drill of the pushed branch, timed: reports/drill/
make drill-runbook  # runbook drills, no model: model down, a bad change reverted
make up        # build the image from uv.lock, then test, gate and gate-break in it, offline
make in-docker T="eval gate"  # make targets in the image, on this checkout
make drill-container  # clean clone to container, timed: reports/drill/
```

## Things agents must not do

- Invent results, numbers, citations or dataset contents.
- Commit model weights, trial caches, `.env` or course zips.
- Make the GitHub repo public or add collaborators.
- Download large models or datasets without asking.
- Edit a case, a label rule or the verdict rule after scored trials have run,
  except through a new, dated entry in `prereg.md`.
- Let a model decide a verdict.
