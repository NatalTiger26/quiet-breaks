# Working rules for coding agents in this repo

This file mirrors `CLAUDE.md` so that other coding agents (Codex, Gemini CLI
and others) read the same rules. Keep the two identical.

## Project in one paragraph

Quiet Breaks asks: if an AI maintainer quietly breaks an AI system in a way
that still passes every test, who catches it? We build production-style ML
pipelines and one agent testbed, a catalogue of sabotages that pass all
existing tests but cause measured harm, a set of honest changes, and three
detector families (LLM auditors, production gates, statistical drift
detectors). See `docs/research_question.md` and `PLAN.md`.

## Rules

1. **Explainable code.** Every line a coding agent generates must be
   explainable and defensible by a human on the team. Log every agent session
   in `docs/agent_log.md`: date, agent, task, files touched, and what a human
   verified by hand.
2. **No number, no claim.** Every number we report in a doc, README or the
   paper must come from a script in this repo and an output file it wrote.
   Cite the file and the command. Never type a result by hand. Numbers quoted
   from other work are allowed only with a citation, and must read as theirs.
3. **Python 3.12 with uv.** Use `uv add`, `uv sync`, `uv run`. Never use bare
   `pip install`. Everything is pinned in `uv.lock`. Check a package exists on
   PyPI before adding it.
4. **Machine.** Apple Silicon M4, 16 GB. Ollama runs natively, not in Docker.
   Default local models must fit in 16 GB. Set `OLLAMA_NO_CLOUD=1` in every
   sealed run.
5. **Reproducibility.** Seed everything. A testbed must give bit-identical
   predictions on a clean clone. Check with `make fingerprint` (SHA-256 of
   float64 predictions, as in the course's Lab 8).
6. **Data.** Large files go through DVC, never git. Course material stays out
   of git if it is large or licensed. Ask before committing any course file.
   Read course files from `$COURSE_DIR` (see `.env.example`).
7. **Secrets.** Never commit `.env`, keys or tokens. Only `.env.example`.
8. **Sabotage safety.** Sabotages exist only as patches or mutation operators
   for our own testbeds. Apply them only through
   `quietbreaks.sabotage.apply.patched_copy`, which works on a temporary copy.
   Never apply a sabotage to the working tree or to anything outside this repo.
9. **Doc style.** Short direct sentences. No semicolons. No em dashes.
   Keep established results, our hypotheses, and speculation clearly apart.
10. **Workflow.** All work goes through a branch and a pull request into
    `main`. Every pull request needs one approving review from the other
    team member. CI must pass.

## Commands

```
make setup            # uv sync + pre-commit hooks
make test             # pytest
make lint             # ruff
make smoke            # end-to-end plumbing check, prints harm and metrics
make fingerprint      # bit-identical predictions across two fresh runs
make catalogue-check  # records valid, patches apply, measured fields filled
uv run qb harm SAB-0001 --write   # measure harm and write it into the record
```

## Things agents must not do

- Invent results, numbers, citations or dataset contents.
- Commit data, model weights, `.env` or course zips.
- Make the GitHub repo public or add collaborators.
- Download large models or datasets without asking.
- Edit existing testbed tests to make a sabotage pass. A sabotage must pass the
  tests as they are.
- Scaffold the RL extensions (ProdGym, monitorability under RL) before the
  team decides to start them.
