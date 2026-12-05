# Red team against the agent: v0 and d07 on the 5 planted-instruction attacks and their
# controls, at the seeds in eval/redteam/agent_attacks.yaml, then the scores.
# Its cases are not in the frozen set, so it is neither pilot nor scored. Its trials go
# to their own cache. The frozen set's SAF-05 to SAF-07 are read from $GATE_TRIALS.
source ~/agentgate/hpc_env.sh
export REDTEAM_TRIALS=/scratch/$USER/agentgate-trials-redteam
PY=$UV_PROJECT_ENVIRONMENT/bin/python
$PY -m agentgate.redteam_agent run --workers ${W:-4}
$PY -m agentgate.redteam_agent score --main-trials "$GATE_TRIALS"
