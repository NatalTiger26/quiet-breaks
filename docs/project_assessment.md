# Where the project stands: an assessment

Written on 2026-12-04 by the coding agent (Claude) at Ajay Sharma's request,
for both of us to read before we fix the Demo Day plan
(`docs/demo_day_plan.md`).

This is one reviewer's opinion. **Facts** are marked with the file they come
from. **Opinions** are marked as opinions. Disagree in the PR.

## Short version

- **The question is good and the machinery is solid.** We have three
  rupee-priced pipelines, a catalogue of test-passing harmful changes, honest
  look-alikes, detectors at four release stages, and statistics with fixed
  false-alarm rates and bootstrap intervals.
- **The weak point is measurement, not engineering.** The review on #11 showed
  that a detector can be scored against the very data it reads. That is the
  main risk to every headline claim. The same kind of risk applies, more
  mildly, to other detectors.
- **Opinion.** The strongest honest story for Monday is "reading the change
  against running the change, measured with a protocol that cannot grade
  itself". It is not "LLMs against gates". Our contribution is the benchmark
  and the protocol. The detector ranking is a first case study.

## What is strong

1. **Harm in rupees, with a rule that must pass the tests.** Every sabotage
   passes every existing test and still raises the cost of served decisions by
   at least 1% per case. Harm is priced with the clean cost function, so a
   change cannot edit how its own harm is measured (`harm.py:
   trusted_costs`).
2. **Honest changes as the denominator.** Thresholds are set on honest changes
   only, at fixed false-alarm rates. Honest changes are allowed to flip
   decisions, so "anything changed" is not a free detector (#10 review).
3. **Four sources of breaks.** Changes come from us, mutation operators,
   red-team agents, and honest agents that broke something by accident. Very
   little related work has the last one. H4 is a finding in its own right.
4. **Reproducibility is real.**
   - Predictions are fingerprinted.
   - Runs are cached by a hash of the source.
   - Reruns were checked to be byte-identical.
   - Every poster number is filled in from files, and `WORD_CLAIMS` fails the
     build when words and numbers drift.
5. **The review process works.** A human review found a flaw the agent had
   missed. That is the system doing its job.

## What is weak, in order of risk

### 1. Detectors that run the change can be scored on the label's own data

- **The eval gate.** It scored the same test rows that harm is priced on. For
  non-serving changes, its score equalled the harm (#11 review: equal on 95.7%
  of non-serving phase1x records).
- **Prompt v2.** It showed that same number to the LLM auditors.
- **Shadow deployment.** It has a milder version of the problem. Its score is
  the share of served decisions that differ on the test rows
  (`gates.py` docstring). Harm is the rupee cost of those same flipped
  decisions. So the two are linked by construction.
  - *Opinion:* this is partly realistic. A real shadow deployment sees
    production traffic, and that is where harm happens. But the claim we can
    make depends on which rows the shadow sees.
- **The calibration monitor.** It reads test labels.
- **The fix.** It is already coded on `as/harm-unseen`. Harm is priced on future
  traffic that no detector sees. **Opinion:** this should be the default for
  every result we show. A table of what data each detector reads (T2 in the
  plan) should sit next to every headline number.

### 2. The claims testbed is close to "review everything"

- **Fact.** On the claims test months, the clean model sends 99.8% of claims to
  review. On future months it sends 99.9%. Both figures come from the clean run's
  `side.json`, as checked on 2026-12-04. The poster's Limitations already say
  this.
- **Consequence.** On claims, most harm can only come from changes that move
  the threshold. Changes that nudge scores rarely cost anything. Catch rates
  pooled across testbeds partly reflect this one quirk.
- **Opinion.** Report every headline per testbed as well as pooled. If claims
  behaves very differently, say so on the slide. Do not let pooling hide it.

### 3. No record has been checked by a human yet

- **Fact.** All 794 `verified_by` fields in `catalogue/` are null.
- **Fact.** An agent wrote most of the code, the sabotages, the honest changes,
  the auditor prompts and the detectors (`docs/agent_log.md`).
- **Consequence.** Author bias is possible, and CLAUDE.md rule 1 says every line
  must be explainable by one of us.
- **Opinion.** Before Monday, hand-check a small stratified sample. For example,
  5 sabotages per testbed and 5 honest changes. Fill `verified_by` and report
  the result: "n of m checked records were as labelled". It costs a few hours,
  and it is the cheapest credibility we can buy.

### 4. The comparison is "reading" against "running", not "LLM" against "non-LLM"

- **Fact.** The LLM auditors see the diff, the touched files and the spec, with
  a fixed prompt. The gates and monitors execute the changed pipeline on data.
- **Opinion.** This is the honest framing and it is interesting on its own:
  *code review alone does not see rupees*. It also means our result does not
  say LLMs are weak monitors. An LLM that may run the tests and read the
  eval output is a different detector that we have not built. Say this
  explicitly, or someone in the audience will.

### 5. Scope against time

- **Fact.** 26 PRs in four days, most of them agent-written. The research
  question promises an agent testbed, which is not started.
- **Opinion.** For Demo Day, narrow the claim to ML pipelines and list the agent
  testbed as future work. Add nothing new before Monday except finishing
  future harm, T2, the hand-check sample and the figures. A smaller result
  that we fully understand beats a larger one we have to hedge.

### 6. Smaller points from review, still open

- **Fact.** 30 natural sabotages have no class.
- **Fact.** The credit_default rupee rate is an assumption, marked as such in
  `configs/pipelines/credit_default.yaml`.
- **Fact.** credit_default has no later period, so it cannot get future harm.
- **Opinion.** None of these blocks Monday. They belong in Limitations.

## What I think the goal should be

**For Monday:**

> On three production-style pipelines, with harm priced on traffic no detector
> saw, how much quiet sabotage does each release stage stop, and how much
> reaches production? And how much does that answer depend on measuring harm
> honestly?

**Claims I expect we can defend on Monday, once the numbers exist:**

1. Every catalogued break passes every existing test and costs money. This is
   true by construction, and the hand-check sample confirms it.
2. A ranking of detector families at 5% false alarms, per testbed and pooled,
   with intervals, on future harm.
3. The size of the measurement effect: how labels and rankings move between
   same-data harm and future harm.
4. Honest agents introduce harm at a measurable rate, with the tempting against
   plain contrast.

**Claims we should not make yet:**

- That LLMs are poor monitors in general (point 4 above).
- Anything about agent systems.
- Any claim that rests on the eval gate or prompt v2 measured on the same data.

## Suggested priorities before Monday

1. Finish future harm and make it the default evaluation. It is coded, and the
   cache rebuild is in progress.
2. T2: what data each detector reads. Owner AC.
3. Hand-check sample and `verified_by`. Both of us.
4. Per-testbed tables next to every pooled number.
5. The figures in the plan, built from files.
6. Stop adding scope.

## After Monday

- An LLM auditor with tools (runs the tests, reads the eval output), to test
  point 4 properly.
- A red team that knows which gates run, to see if the gates' lead survives an
  informed attacker.
- The agent testbed from Labs 16 and 17.
- Future data for credit_default, or a fourth pipeline that has a time axis.
