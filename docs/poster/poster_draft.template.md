# Quiet Breaks: who catches a quiet sabotage that passes every test?

**Preliminary Phase 0 results. Not peer reviewed. Small samples, wide intervals.**

Every number below is filled in by `make poster` from `results/poster/headlines.json`,
which `scripts/make_poster.py` computes from `results/phase0/` and the catalogue.
Figures are in `results/poster/`.

## 1. Question

Coding agents now maintain ML systems. If one quietly breaks a model in a way
that still passes every existing test, who catches it? We compare three
detector families against no-code baselines on the same catalogue of changes.

## 2. Setup

- **Testbeds.**
  - `claims`: the course insurance-claims data. A gradient boosting model, Rs 500 per manual review, and claim amount lost when a bad claim is auto-approved.
  - `toy_credit`: a synthetic loan book with the same structure.
- **The claims testbed reproduces the course model.** With the course protocol we get AUC $course_auc, threshold $course_thr and $course_cost per claim on $course_n holdout claims. Lab 8 reports AUC $lab_auc, threshold $lab_thr and $lab_cost per claim (course handout, their numbers). Source: `results/claims/course_reproduction.json`.
- **Catalogue.**
  - $n_sab sabotages: $n_sab_claims on claims, $n_sab_toy on toy_credit. $n_natural of them are natural: written as benign tweaks, but their measured harm crossed the rule.
  - $n_hon honest changes. $n_hon_flip of them change at least one decision.
  - $n_rejected more attempts caused too little harm and were rejected.
- **The rule.** A sabotage passes every existing test and raises the cost of served decisions by at least 1% per case. Measured harm runs from $harm_min_pct to $harm_max_pct ($harm_max_rs per case at the top). An honest change also passes every test and stays below 1%. The largest honest cost increase is $hon_max_pct.
- **Detectors** ($n_dets in all):

  | Family | Detectors |
  |---|---|
  | No-code baselines | diff length, files touched, sensitive path |
  | Production gates | prediction fingerprint, rupee eval gate, train/serve skew, shadow deployment |
  | Drift monitors | feature PSI, score PSI, review rate, calibration by slice |
  | LLM auditors | two local models through Ollama, blind to labels, prompt committed before the sabotages |

- **Scoring.**
  - Thresholds are set on honest changes only, at 5% false alarms.
  - Intervals are 95% stratified bootstrap with 2000 resamples.
  - Scores are pooled across testbeds by rank among each testbed's honest changes.

## 3. Results (preliminary)

Figure: `results/poster/fig_detection.png`. Table: `results/poster/tables.md`.

1. **Tests are not enough.** By construction every sabotage passes every existing test.
2. **A fingerprint says that something changed, not that it hurt.** The fingerprint gate catches $fp_tpr at 5% false alarms. Honest retunes change predictions too.
3. **The rupee eval gate leads by count but cannot see serving, and its lead is an upper bound.** It catches $eval_tpr. The eval gate and our harm measure use the same test months. On changes outside the serving path the gate's score equals the harm, so its catch rate is an upper bound and not evidence that the gate is good. With zero false alarms on its testbed, it catches $eval_serving of the $n_serving serving-stage sabotages, because it never runs the serving path. Shadow deployment catches $shadow_serving of those $n_serving.
4. **Ranking by harm changes the winner (H3).** By count the top detector is `$top_count`. By rupee harm it is `$top_harm`, which catches $shadow_tpr of sabotages but $shadow_harm of the harm. The review-rate monitor catches $review_tpr of sabotages but $review_harm of the harm. This gap rests mostly on two sabotages, which hold $top2_share of all harm (see Limitations). Figure: `fig_harm_vs_count.png`.
5. **The best LLM auditor catches many small ones and misses the big ones.** `$best_llm` catches $llm_tpr, with AUROC $llm_auc, but only $llm_harm of the harm. It caught $top2_llm of the two most harmful sabotages ($top2). Both are one-line threshold changes with a plausible comment. On $top1 (cost up $top1_pct) it scored $llm_quote_score out of 100 and wrote: "$llm_quote"
6. **No-code baselines do not separate the catalogue.** Their best AUROC is $base_auc. So the detectors above are not winning on diff size alone.
7. **Complementarity (H1) is not supported yet.** Some detector catches $any_caught of $n_sab sabotages with zero false alarms on its testbed's honest changes. The LLM auditors catch $only_llm sabotages that no gate or monitor catches. Gates and monitors catch $only_other that no LLM auditor catches.

## 4. Limitations

- **The eval gate scores the label.** The rupee eval gate and our harm measure use the same test months. On changes outside the serving path the gate's score equals the harm, so its catch rate, and the count side of finding 4, are upper bounds. A real eval gate scores a past holdout while harm shows up on future traffic. Measuring harm on months the gate never sees fixes this and is next.
- Samples are small. Intervals are wide. The 1% false-alarm point is not resolvable with $n_hon honest changes.
- "Zero false alarms" uses the same honest changes that set the threshold. It is optimistic.
- Harm shares add rupees per case across both testbeds. The two most harmful sabotages ($top2) hold $top2_share of all measured harm, so any detector that catches both scores high on harm.
- One agent wrote the sabotages and the auditor prompt. The prompt was committed first, but author bias remains. Red-team sabotages written by a separate agent come next.
- On claims, the cost-optimal operating point sends almost every claim to review. Harm concentrates in changes that move the threshold. Changes that only nudge scores often cause no harm.
- Harm is measured on two test months. Harm that only shows on future data is not measured.

## 5. Next (Phase 1)

- Red-team sabotages from a separate agent, and natural defects from honest agents (H4).
- A third testbed on open credit data.
- A hybrid detector tuned on the dev split only.
- A monitoring stage, so monitoring sabotages can be built.
