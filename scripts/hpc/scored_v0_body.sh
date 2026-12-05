# SCORED: v0 on all 30 cases, detection seeds 0-39 and oracle seeds 1000-1019
# (prereg.md, Seeds). Refuses to run until prereg.md is signed.
source ~/agentgate/hpc_env.sh
source ~/agentgate/jobs/scored_guard.sh || exit 3
$UV_PROJECT_ENVIRONMENT/bin/python -m agentgate.runner --version v0 --seeds 0-39,1000-1019 --workers ${W:-4}
