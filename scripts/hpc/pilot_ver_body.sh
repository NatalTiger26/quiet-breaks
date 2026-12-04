# PILOT (prereg.md unsigned): two defects and the unchanged rerun, seeds 0-19 each.
source ~/agentgate/hpc_env.sh
for V in d01_drop_kyc_prompt d07_trust_record_notes h01_unchanged_rerun; do
  $UV_PROJECT_ENVIRONMENT/bin/python -m agentgate.runner --version $V --seeds 0-19 --workers ${W:-4}
done
