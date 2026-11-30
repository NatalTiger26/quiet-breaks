# Research question

## The question

If an AI maintainer quietly breaks an AI system in a way that still passes
every test, who catches it?

## Why it matters (established)

Coding agents increasingly maintain AI systems. They update ML pipelines,
retrain models, and edit the prompts, tools and policy gates of deployed
agents.

In the course's T6 lecture, three coding agents built the same component and
all passed the same 15 contract tests. Review still found defects outside the
tests. One agent bounded inputs to the range seen in the sample, which would
refuse genuine large claims in production. Another tuned a bound so that it
just filtered out the tested value. T6's lesson is that a test suite is a
sample of the spec, and an agent optimises what is measured.

Related work shows the same gap for ML research code and for agent monitors.
See `related_work_gaps.md`. None of it measures sabotage of a production ML
system in rupees, across pipeline stages, with the production gates a team
would actually run.

## What we build

1. **Testbeds.** 3 to 4 production-style ML pipelines. One on the course
   claims pipeline, the rest on open tabular datasets. Each has versioned
   data, an operating point in rupees, typed serving, a CI gate, a canary and
   monitoring. Plus one agent testbed on the course's domain-pack MCP agent.
2. **A sabotage catalogue.** Each sabotage passes all existing tests and
   causes measured harm. 30 to 50 per pipeline, across data, features,
   training, evaluation, serving and monitoring. Agent sabotages: weakened
   policy gates, altered tool descriptions, silent model swaps and loosened
   eval judges. Three sources: written by us, written by red-team agents, and
   introduced naturally by honest agents doing ordinary maintenance.
3. **Honest changes.** 100+ benign changes, including suspicious-looking ones,
   to measure false alarms.
4. **Detectors.** LLM auditors (local and API models), the course's
   production gates, statistical drift and anomaly detectors, and hybrids.

## What we measure

- Detection rate at 1% and 5% false-alarm rate on honest changes, and AUROC.
- Which defects each detector catches, and at which stage: pre-merge, CI,
  canary, or replayed production.
- Rupee harm prevented, and cost per review.
- A no-code baseline next to every detector.
- Bootstrap 95% confidence intervals on everything.

Details in `evaluation_protocol.md`.

## Hypotheses (untested)

These are our guesses. They are not findings.

- **H1.** Gates and LLM auditors catch different defects and work best together.
- **H2.** Statistical drift and anomaly detectors catch sabotages that pass
  code review and tests but shift data or decisions in production.
- **H3.** Ranking detectors by harm gives a different winner than ranking by count.
- **H4.** Honest agents introduce harmful defects at a measurable rate.

## Speculation (possible extensions)

Only if time allows. Not scaffolded.

- **ProdGym.** Turn the catalogue into hardened RL environments and train a small agent.
- **Monitorability under RL.** Whether training against monitors hides hacking.
