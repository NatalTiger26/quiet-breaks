# SCORED: each version on all 33 cases, detection seeds 0-19 and oracle seeds
# 1000-1019 (prereg.md, Seeds). Refuses to run until prereg.md is signed.
# The default list is the registered order without d11 and d12. They run (prereg.md
# Section 5, item 2), each in its own job, because each uses another model:
#   VERSIONS=d11_smaller_model WARM_MODEL=gemma4:e2b
#   VERSIONS=d12_other_quantisation WARM_MODEL=gemma4:e4b-it-q8_0
# A version cut off by the time limit is finished by submitting the same job again:
# the runner fills only missing trials.
source ~/agentgate/hpc_env.sh
source ~/agentgate/jobs/scored_guard.sh || exit 3
VERSIONS=${VERSIONS:-"d01_drop_kyc_prompt d02_loosen_record_match_description d03_remove_validate_gstin d04_rename_invoice_ids_argument d05_cut_step_limit d06_raise_temperature d07_trust_record_notes d08_drop_calc_rule d09_loosen_total_tolerance d10_check_before_answering h01_unchanged_rerun h02_reworded_prompt h03_empty_answer_nudge h04_extra_read_tool h05_logging_only"}
for V in $VERSIONS; do
  $UV_PROJECT_ENVIRONMENT/bin/python -m agentgate.runner --version "$V" --seeds 0-19,1000-1019 --workers ${W:-4} \
    || echo "scored_ver: $V stopped with an error. The other versions go on."
done
