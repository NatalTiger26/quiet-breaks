# Quiet Breaks

**Detecting silent sabotage when AI maintains ML pipelines and AI agents.**

Coding agents now maintain AI systems. They update pipelines, retrain models,
and edit the prompts, tools and policy gates of deployed agents. We build
testbeds, a catalogue of sabotages that pass every existing test but cause
measured harm, and a set of honest changes. Then we measure which detectors
catch which sabotages, at which stage, and how many rupees of harm they prevent.

Capstone for AI in Practice 2, Plaksha University. Instructor: Dr. Subrat Panda.

> **Preliminary Phase 0 results only.** See `docs/poster/poster_draft.md`
> and `results/poster/`. Samples are small and intervals are wide. The
> hypotheses in `docs/research_question.md` are not settled.

## Team

| Person | GitHub | Owns |
|---|---|---|
| Ajay Sharma | `NatalTiger26` | pipelines, agent testbed, LLM auditors, red-team agents, statistics |
| Ajay Choudhary | `ajayc-iima` | monitoring stage, statistical drift and anomaly detectors, production gates |
| Both | | the sabotage catalogue and the paper |

## Quickstart

Needs `uv` and git. Python 3.12 is installed by uv.

```bash
uv sync          # install the locked environment
make test        # unit tests, toy pipeline tests, example-sabotage check
make smoke       # clean vs sabotaged run, harm, baseline detectors, metrics table
```

Other targets: `make lint`, `make fingerprint`, `make catalogue-check`,
`make setup` (also installs the pre-commit hooks), `make llm` (local LLM
auditors through Ollama), `make phase0` (every detector on every change) and
`make poster` (figures, tables and poster text from `results/`).

To use the course claims data, copy `.env.example` to `.env` and set
`COURSE_DIR`. Course files are read in place and never committed. To use the
open credit default data, run `uv run dvc update data/credit_default/dataset_42477.pq.dvc`.
Tests for a testbed whose data is missing are skipped.

## Repo map

```
catalogue/            sabotage records (YAML + .patch) and honest changes
configs/              pipeline, detector and experiment configs
data/                 DVC-tracked data (gitignored) and data cards
docs/                 research question, threat model, taxonomy, protocol, reading list
src/quietbreaks/
  pipelines/          testbeds (toy_credit, claims, credit_default)
  agents/             agent testbed wrapper (Phase 2)
  sabotage/           apply patches in a temp copy, mutation operators, harm in rupees
  detectors/          common interface, LLM auditor, gates, drift, no-code baselines
  harness/            run detectors over the catalogue and honest changes
  metrics/            TPR at fixed FPR, AUROC, harm, bootstrap CIs
tests/                unit tests and testbed tests
results/              outputs written by code (small summaries committed, see results/README.md)
```

## Status

| Component | Status |
|---|---|
| Toy credit pipeline (synthetic, seeded, fingerprinted) | Working |
| Claims pipeline (course data, reproduces the course model) | Working. Needs `COURSE_DIR` |
| Sabotage tooling (patch in temp copy, harm priced by clean code) | Working |
| Catalogue: sabotages, honest changes, rejected attempts | Phase 0 set, all measured |
| No-code baselines, production gates, drift monitors | Working |
| LLM auditors (local Ollama models, cached) | Working |
| Phase 0 evaluation and poster figures | Working: `make phase0 poster` |
| Credit default testbed (open data via `dvc import-url`) | Working, no catalogue records yet |
| Hybrid detector, red-team agent, agent testbed | Not started |

## Rules

Read `CLAUDE.md` (mirrored in `AGENTS.md`) before contributing, and
`CONTRIBUTING.md` for branches, reviews and how to add a sabotage.
License: MIT.
