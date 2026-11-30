# Quiet Breaks

**Detecting silent sabotage when AI maintains ML pipelines and AI agents.**

Coding agents now maintain AI systems. They update pipelines, retrain models,
and edit the prompts, tools and policy gates of deployed agents. We build
testbeds, a catalogue of sabotages that pass every existing test but cause
measured harm, and a set of honest changes. Then we measure which detectors
catch which sabotages, at which stage, and how many rupees of harm they prevent.

Capstone for AI in Practice 2, Plaksha University. Instructor: Dr. Subrat Panda.

> **Results are not yet available.** Nothing in this repo is a finding yet.
> The hypotheses in `docs/research_question.md` are untested.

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
`make setup` (also installs the pre-commit hooks).

To use the course claims data later, copy `.env.example` to `.env` and set
`COURSE_DIR`. Course files are read in place and never committed.

## Repo map

```
catalogue/            sabotage records (YAML + .patch) and honest changes
configs/              pipeline, detector and experiment configs
data/                 DVC-tracked data (gitignored) and data cards
docs/                 research question, threat model, taxonomy, protocol, reading list
src/quietbreaks/
  pipelines/          testbeds (toy_credit now, claims and open datasets next)
  agents/             agent testbed wrapper (Phase 2)
  sabotage/           apply patches in a temp copy, mutation operators, harm in rupees
  detectors/          common interface, LLM auditor, gates, drift, no-code baselines
  harness/            run detectors over the catalogue and honest changes
  metrics/            TPR at fixed FPR, AUROC, harm, bootstrap CIs
tests/                unit tests and testbed tests
results/              outputs written by code (gitignored)
```

## Status

| Component | Status |
|---|---|
| Toy credit pipeline (synthetic, seeded, fingerprinted) | Working |
| Sabotage tooling (patch in temp copy, harm in rupees) | Working |
| Example sabotage SAB-0001 and 4 honest changes | Working |
| No-code baseline detectors | Working |
| Detection metrics and bootstrap CIs | Working, unit-tested |
| LLM auditor, production gates, drift detectors | Stubs (return a dummy score) |
| Claims pipeline and open-data pipelines | Not started |
| Agent testbed | Not started |
| Results | None yet |

## Rules

Read `CLAUDE.md` (mirrored in `AGENTS.md`) before contributing, and
`CONTRIBUTING.md` for branches, reviews and how to add a sabotage.
License: MIT.
