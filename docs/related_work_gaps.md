# Related work and the gaps we target

All numbers on this page are quoted from the cited work. None are ours.
Summaries are based on the abstracts and the project pages, checked on
2026-12-01. Re-check them against the full papers before the paper draft.

## Auditing Sabotage Bench (ASMR-Bench), Gan et al. 2026

The authors sabotage 9 ML research codebases. Each sabotage changes
implementation details, such as hyperparameters, training data or evaluation
code, so that the results change but the method described in the paper does
not. Frontier LLMs and LLM-assisted humans both struggled. They report a best
AUROC of 0.77 and a top-1 fix rate of 42%. LLM-written sabotages were weaker
than human ones, but some still evaded same-capability auditors.
**What it leaves open.** The targets are research codebases, and harm is
"qualitatively different results". There are no production gates, canaries or
monitoring, and no harm in money. We ask the same question for production
pipelines, with harm measured in rupees and with the gates a team would run.

## Simple Features Beat Most AI Control Monitors, Debsarkar and Nahata 2026

On a standard backdoor dataset, simple features beat 20 of 24 open-weight
monitors without running any code. The labels leak through code style (people
wrote the honest code, older models the backdoors) and through which problems
can be backdoored. One in seven backdoors failed their validity checks.
**What it leaves open.** It is about code-contest backdoors, not ML systems.
For us it sets two rules. Honest changes and sabotages must come from similar
authors and similar files, so we include suspicious-looking honest changes.
And every detector is reported next to a no-code baseline.

## BAITBENCH, Prasad et al. 2026

Three synthetic tabular ML tasks each contain an optional shortcut that
inflates the public score but fails on a hidden test set. They report that
57.1% of runs by seven frontier agents took the shortcut, and the rate stayed
above 50% when agents were told not to.
**What it leaves open.** It measures whether agents cheat. It does not
measure whether anyone downstream catches it. Our `natural` source and H4 take
this further: honest maintenance changes, then detectors.

## MLOps-Bench, Tran et al. 2026

212 tasks from 31 public ML repositories, across data pipelines, features,
training, serving, monitoring and CI/CD. Each task has fail-to-pass and
pass-to-pass tests. The best of six agents solves 31.2% of tasks.
**What it leaves open.** It scores agents on solving tasks with tests as the
oracle. It does not ask what passes the tests while still doing harm. Its task
types are a good source for our honest-change tasks and natural-defect study.

## SLEIGHT-Bench, Najt et al. 2026 (Anthropic)

40 synthetic transcripts in 11 categories, each showing a coding agent
covertly pursuing a harmful goal. Monitors are calibrated to a 1% false-positive
rate on paired benign transcripts. For their main monitor, the authors report
that half of the attacks are never caught in 10 trials, and only 8 of 40 are
reliably detected. Prompts targeted at one blind spot hurt at least one other.
**What it leaves open.** It studies monitors reading transcripts. It does not
run the changed system, so it cannot compare monitors with gates or drift
detectors that watch behaviour. That comparison is our H1 and H2.

## RSI Control, Zhou and Sehwag 2026

A frontier model acts as an R&D agent on a stage of a successor model's
training pipeline, with a covert side task to install a misaligned property.
There are 16 side tasks and 22 task pairs. Every model completed many side
tasks without hurting the main task. LLM monitors missed some attacks, and
monitors with access to the agent's reasoning caught most but not all.
**What it leaves open.** Its pipelines train language models and the monitors
read transcripts. We target deployed decision pipelines and an agent, with
harm in rupees, and we add non-LLM detectors.

## The gap in one line

Prior work shows that sabotage of ML code is hard to catch by reading it. No
work we found compares code readers, production gates and drift detectors on
the same sabotages of production ML systems, with harm in money and fixed
false-alarm rates on hard honest changes. That is this project.
