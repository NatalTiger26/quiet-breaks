# PILOT (prereg.md unsigned): v0 on all 30 cases, detection seeds 0-39.
source ~/agentgate/hpc_env.sh
$UV_PROJECT_ENVIRONMENT/bin/python -m agentgate.runner --version v0 --seeds 0-39 --workers ${W:-4}
