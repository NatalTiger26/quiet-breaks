# Slides outline (7 slides, about 8 minutes)

Preliminary Phase 0. Every number is filled in by `make poster` from
`results/poster/headlines.json`.

1. **The question.**
   - Coding agents maintain ML systems.
   - What if one quietly breaks a model and every test still passes? Who catches it?
   - One picture: a diff with a plausible comment, a green CI badge, and a rupee loss.
2. **What we built.**
   - Two testbeds. The claims testbed reproduces the course model: AUC $course_auc vs the course's $lab_auc.
   - A catalogue of $n_sab sabotages and $n_hon honest changes. Each sabotage passes every test and costs at least 1%.
   - $n_dets detectors in four groups.
3. **Every sabotage passes the tests and still costs money.**
   - Figure: `fig_harm.png`.
   - Harm runs from $harm_min_pct to $harm_max_pct of the clean cost per case.
   - $n_natural sabotages began as benign tweaks.
4. **Who catches what.**
   - Figure: `fig_detection.png`.
   - The rupee eval gate catches $eval_tpr. This is an upper bound: the gate and our harm measure use the same test months, so on non-serving changes its score equals the harm.
   - The fingerprint gate catches $fp_tpr.
   - No-code baselines top out at AUROC $base_auc.
5. **Where each detector is blind.**
   - Figure: `fig_catch_matrix.png`.
   - The eval gate catches $eval_serving of $n_serving serving sabotages. Shadow deployment catches $shadow_serving.
6. **Count vs harm (H3).**
   - Figure: `fig_harm_vs_count.png`.
   - The winner by count is `$top_count`. The winner by harm is `$top_harm`.
   - Caveat: two sabotages hold $top2_share of all measured harm.
   - `$best_llm` catches $llm_tpr but only $llm_harm of the harm. It caught $top2_llm of the two most harmful ($top2).
7. **Limits and next steps.**
   - The eval gate and harm share the same test months, so the eval gate's lead is an upper bound.
   - Small samples, and in-sample zero-false-alarm thresholds.
   - Same author for the sabotages and the prompt.
   - Next: harm measured on months the gates never see, red-team agents, natural defects (H4), a hybrid detector, and a third testbed.
