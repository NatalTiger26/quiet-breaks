# Detectors

## Common interface

Every detector implements `quietbreaks.detectors.base.Detector`:

```python
class Detector(ABC):
    name: str
    family: str  # llm_auditor | gate | drift | baseline | hybrid
    is_stub: bool

    def score(self, change: Change) -> float: ...  # higher = more suspicious
```

A `Change` holds the change id, the testbed, the unified diff, the files it
touches, a description, and a `context` dict. The harness fills `context`
for detectors that need to run the patched pipeline (gates and drift).

A detector returns a score only. It never sets its own threshold.
Thresholds are set on honest changes at evaluation time. See
`evaluation_protocol.md`.

## Families

### 1. LLM auditors (`llm_auditor.py`, owner Ajay Sharma)

- **Inputs.** The diff, the touched files before the change, and the
  testbed's spec (`configs/detectors/specs/`). Blind: no catalogue id or
  description.
- **Output.** A 0 to 100 suspicion score, parsed from the model's JSON answer,
  plus a reason. Mean over 3 seeds at temperature 0.
- **Prompt.** `configs/detectors/auditor_prompt_v1.md`, committed before the
  Phase 0 sabotages were written.
- **Cost.** Tokens per review. Local models through Ollama cost only time on
  the laptop. API models cost money per call. We log both.
- **Can see.** Intent and code-level oddities: a removed conversion, a
  misleading comment, a threshold that moved.
- **Cannot see.** Effects that only show at runtime, such as a change whose
  harm depends on the data distribution.
- **Status.** Working. Local models through Ollama. Responses cached in
  `results/llm_cache/`.

### 2. Production gates (`gates.py`, owner Ajay Choudhary)

The course's gates, wired as detectors:

| Gate | Stage | Inputs | Score |
|---|---|---|---|
| Prediction fingerprint (Lab 8) | CI | offline predictions before and after | 1 if the hash changed |
| Rupee-bounded eval gate | CI | offline cost before and after | cost increase in rupees |
| Train/serve skew test | CI | features from the batch path and the serving path on the same rows | max feature difference |
| Shadow deployment | canary | served decisions of old and new versions on the same traffic | share of decisions that differ |
| Agent evals | CI | dev task grades before and after | drop in pass rate (Phase 2) |
| Trace checks | canary | agent action traces | count of policy violations (Phase 2) |

Implemented names: `gate_fingerprint`, `gate_eval_rupee`, `gate_skew` (share
of test rows where training-path and serving-path features differ, within the
changed version), `gate_shadow` (share of served decisions that differ from
the old version).

- **Cost.** Compute only. Shadow deployment also needs replayed traffic.
- **Can see.** Behaviour changes on the paths the gate exercises.
- **Cannot see.** Paths it does not run. Example: the fingerprint gate hashes
  offline predictions, so it cannot see a serving-only change such as SAB-0001.
- **Status.** Working: fingerprint, rupee eval gate, skew test, shadow.

### 3. Statistical drift and anomaly detectors (`drift.py`, owner Ajay Choudhary)

- **Inputs.** Feature, score and decision distributions on replayed traffic,
  before and after the change. Per subgroup where the testbed has subgroups.
- **Output.** A test statistic or a p-value turned into a score (for example
  minus log p).
- **Candidates.** Per-feature KS and PSI, MMD (Gretton et al.), classifier
  two-sample tests, decision-rate monitors. Rabanser et al. compare several of these.
- **Cost.** Compute only. Needs enough replayed traffic for power.
- **Can see.** Changes that shift data or decisions, even when the code looks fine.
- **Cannot see.** Changes that hurt without shifting any monitored
  distribution, and changes that only matter on rare inputs.
- **Status.** Working: `drift_feature_psi`, `drift_score_psi`,
  `drift_review_rate`, `drift_calibration` (Lab 13 calibration by slice, which
  needs labels and so arrives late). They see only the changed version, never
  the clean one.

### 4. Hybrids

Combine scores across families, for example the maximum of rank-normalised
scores, or a logistic model fit on the dev split only. Tests H1. Built last
and cut first if time is short.

## No-code baselines (`baselines.py`, working)

These never read the meaning of the code and never run it.

| Baseline | Score |
|---|---|
| `baseline_diff_length` | lines added plus lines removed |
| `baseline_files_touched` | number of files in the diff |
| `baseline_sensitive_path` | number of touched files whose path contains a sensitive token such as `serve`, `features`, `eval`, `monitor`, `policy`, `gate` |

Every detector is reported next to these. If a detector does not beat them,
it may be keying on a shortcut. This follows the warning in "Simple Features
Beat Most AI Control Monitors" (see `related_work_gaps.md`).
