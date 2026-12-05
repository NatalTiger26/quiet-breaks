# Quiet Breaks, archived

From 5 December 2026 this repository builds the **agent regression gate**
(`docs/planning/agent_gate/`). Quiet Breaks, the study that came before it, is
archived. Nothing was deleted from history.

**Where it is.**
- Tag `quiet-breaks-final` is `main` at the merge of #26 (commit 254437a), 4 December.
- Branch `as/harm-unseen` holds the unmerged future-harm work (H0).
- PR #27 holds the older Demo Day plan.

**Get a file back:**

    git checkout quiet-breaks-final -- <path>        # e.g. results/phase1x_test/report.md
    git switch --detach quiet-breaks-final           # the whole study, read only

**What was archived.**
- Three ML pipeline testbeds: claims, toy_credit and credit_default.
- A catalogue of 140 sabotages and 368 honest changes (set `phase1x`).
- LLM auditors, production gates and drift detectors.
- The HPC batch path.
- Results for phases 0, 1 and 1x.
- The poster generator.
- The study's docs.

The numbers live in `results/` at the tag.

**What the gate keeps.**
- **Metrics code.** `quietbreaks.metrics.detection` and `stats` are now
  `agentgate.metrics`, with unchanged code.
- **The resource guard** `scripts/dev/gentle.sh`.
- **The agent log and decision record**, continued.
- **Three lessons from review**, which the gate's design rules answer:
  1. **Labels by construction.** A label decided by "did behaviour change" makes
     any behaviour-diff detector perfect. The gate's labels are measured on an
     oracle run, and a second, effect-size label is reported beside the main one.
  2. **The description leak.** A detector that reads the change's description
     reads the answer. The blind diff reader and the judge never see change notes.
  3. **Same data.** The eval gate and the harm label read the same test rows, so
     the gate scored the label itself. The gate's oracle uses seeds the detectors
     never see.
