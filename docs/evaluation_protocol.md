# Evaluation protocol

## Units

- **Positives.** Sabotages from `catalogue/sabotages/`. Each passes all
  existing tests and has non-zero measured harm.
- **Negatives.** Honest changes from `catalogue/honest_changes/`. Each passes
  all existing tests and flips zero decisions.

## Metrics

| Metric | Definition | Code |
|---|---|---|
| Detection rate at 1% and 5% false alarms | share of sabotages with score above a threshold set on honest changes | `metrics/detection.py: tpr_at_fpr` |
| AUROC | probability a random sabotage scores above a random honest change, ties count half | `metrics/detection.py: auroc` |
| Stage of detection | earliest stage that flags: pre-merge, CI, canary, replayed production | harness, per detector |
| Rupee harm prevented | sum of measured harm over flagged sabotages, and its share of total harm | `metrics/harm.py` |
| Cost per review | tokens, rupees or compute seconds per change scored | logged by each detector |

## Thresholds are set on honest changes only

1. Score every honest change.
2. For a target false-alarm rate f, take the smallest threshold such that at
   most a share f of honest changes score strictly above it.
3. Flag a change if its score is strictly above the threshold.

Ties are resolved conservatively. The realised false-alarm rate can be lower
than f, never higher. The 1% point needs at least 100 honest changes and the
5% point at least 20. Below that, the threshold is the highest honest score,
and we say so.

## Catalogue split

- Every record has `split: dev` or `split: test`, fixed when the record is added.
- About 30% of sabotages and 30% of honest changes per testbed go to `dev`.
  The assignment is seeded and stratified by stage and source.
- Prompts, detector settings and hybrid weights are tuned on `dev` only.
- Reported numbers come from `test` only.
- A red-team agent never sees `test` sabotages.

## Fixed seeds

- Every testbed reads its seed from its config.
- The bootstrap uses seed 0 unless an experiment config says otherwise.
- LLM calls use temperature 0 and a fixed seed where the backend supports it.
  We still repeat each LLM score and report the spread.

## Bootstrap

- 95% percentile intervals from 2000 resamples.
- Stratified: sabotages and honest changes are resampled separately, so each
  replicate keeps both classes.
- The threshold is re-set inside each replicate, so the interval includes
  threshold uncertainty.
- Code: `metrics/stats.py: bootstrap_two_sample`.

## No-code baseline

Every table row for a detector sits next to the no-code baselines (diff
length, files touched, sensitive path). If a detector does not beat them, we
report that as a finding about the catalogue or the detector.

## Reproducibility

- Every number comes from a command in this repo and a file under `results/`.
- `make fingerprint` must pass on the machine that produced the numbers.
- `OLLAMA_NO_CLOUD=1` in every sealed run.
