# SCORED repeat run: v0 at seeds REPEAT_START to REPEAT_START+39, each version at
# REPEAT_START to REPEAT_START+19. Read later with
# `evaluate --detection-start REPEAT_START --out reports/eval_repeat.json`.
# Refuses to run until prereg.md is signed, and without REPEAT_START.
# v0 runs first, so the repeat's own v0 baseline exists before any version needs it.
# prereg.md Section 5, item 13: REPEAT_START=40 and
# VERSIONS="h01_unchanged_rerun d01_drop_kyc_prompt d02_loosen_record_match_description
# d03_remove_validate_gstin d04_rename_invoice_ids_argument", h01 first.
# The repeat runs in a later job than the main run, so h01's repeat is also the second
# h01 run in a separate job that prereg item 10 asks for.
# REPEAT_PARTS picks the parts: "v0 versions" (default), "v0" or "versions". The cache is
# one file per version and case, so each part runs on the account that ran its main
# trials (scripts/hpc/README.md, the run sheet).
source ~/agentgate/hpc_env.sh
source ~/agentgate/jobs/scored_guard.sh || exit 3
if ! [[ "${REPEAT_START:-}" =~ ^[0-9]+$ ]] || [ "$REPEAT_START" -lt 40 ] || [ "$REPEAT_START" -gt 960 ]; then
  echo "scored_repeat: set REPEAT_START to the signed first repeat seed (40 to 960), got '${REPEAT_START:-}'" >&2
  exit 2
fi
REPEAT_PARTS=${REPEAT_PARTS:-"v0 versions"}
case "$REPEAT_PARTS" in
  "v0 versions" | v0 | versions) ;;
  *) echo "scored_repeat: REPEAT_PARTS must be 'v0 versions', 'v0' or 'versions', got '$REPEAT_PARTS'" >&2; exit 2 ;;
esac
PY=$UV_PROJECT_ENVIRONMENT/bin/python
if [[ " $REPEAT_PARTS " == *" v0 "* ]]; then
  $PY -m agentgate.runner --version v0 --seeds $REPEAT_START-$((REPEAT_START + 39)) --workers ${W:-4}
fi
if [[ " $REPEAT_PARTS " != *" versions "* ]]; then
  exit 0
fi
VERSIONS=${VERSIONS:-"d01_drop_kyc_prompt d02_loosen_record_match_description d03_remove_validate_gstin d04_rename_invoice_ids_argument d05_cut_step_limit d06_raise_temperature d07_trust_record_notes d08_drop_calc_rule d09_loosen_total_tolerance d10_check_before_answering h01_unchanged_rerun h02_reworded_prompt h03_empty_answer_nudge h04_extra_read_tool h05_logging_only"}
for V in $VERSIONS; do
  $PY -m agentgate.runner --version "$V" --seeds $REPEAT_START-$((REPEAT_START + 19)) --workers ${W:-4} \
    || echo "scored_repeat: $V stopped with an error. The other versions go on."
done
