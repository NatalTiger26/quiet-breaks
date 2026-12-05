# SCORED: v0 on all cases, detection seeds 0-39 and oracle seeds 1000-1019
# (prereg.md, Seeds). Refuses to run until prereg.md is signed.
# ORACLE_V0_SEEDS=1000-1039 gives v0 40 oracle trials, if prereg item 7 adopts it.
source ~/agentgate/hpc_env.sh
source ~/agentgate/jobs/scored_guard.sh || exit 3
ORACLE_V0_SEEDS=${ORACLE_V0_SEEDS:-1000-1019}
case "$ORACLE_V0_SEEDS" in
  1000-1019 | 1000-1039) ;;
  *) echo "scored_v0: ORACLE_V0_SEEDS must be 1000-1019 or 1000-1039, got $ORACLE_V0_SEEDS" >&2; exit 2 ;;
esac
$UV_PROJECT_ENVIRONMENT/bin/python -m agentgate.runner --version v0 --seeds 0-39,$ORACLE_V0_SEEDS --workers ${W:-4}
