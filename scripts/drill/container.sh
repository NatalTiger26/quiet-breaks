#!/usr/bin/env bash
# Container drill (plan v4, Section 8, "clean clone to container"): clone the repo fresh,
# build the gate's image with `make up`, and check that the container works with the
# host's files and the host's model endpoint. No model is called and no trial runs.
#
#   scripts/drill/container.sh [REF] [OUT]
#
# REF  the branch, tag or commit to clone (default: the current branch)
# OUT  where to write the timings (default: reports/drill/container_<host>.txt)
#
# DRILL_COLD_CACHE=1 builds with --no-cache, so every layer is built again and uv
# downloads every package. The two base images come from the local image store if they
# are there. DOCKER_BUILD_FLAGS passes through to `docker build` (see the Makefile).
#
# The clone lives in a temporary directory and is removed at the end. Only OUT is
# written in this working tree. The stand-in endpoint listens on all interfaces for the
# length of one trial, because a container reaches the host through its bridge address.
set -u

here="$(cd "$(dirname "$0")/../.." && pwd)"
ref="${1:-$(git -C "$here" rev-parse --abbrev-ref HEAD)}"
host="$(hostname -s 2>/dev/null || hostname)"
out="${2:-$here/reports/drill/container_${host}.txt}"
url="$(git -C "$here" remote get-url origin)"
work="$(mktemp -d -t container-XXXXXX)"
port=18735
pid=""
image="agentgate:drill"
trap '[ -n "$pid" ] && kill "$pid" 2>/dev/null; rm -rf "$work"' EXIT
mkdir -p "$(dirname "$out")"
cache="warm (the daemon's build cache)"
if [ "${DRILL_COLD_CACHE:-0}" = 1 ]; then
  export DOCKER_BUILD_FLAGS="${DOCKER_BUILD_FLAGS:-} --no-cache"
  cache="cold (--no-cache)"
fi

fails=0
log() { printf '%s\n' "$*" | tee -a "$out"; }
secs() { awk -v a="$1" -v b="$2" 'BEGIN { printf "%.1f", b - a }'; }
step() {  # step NAME EXPECT COMMAND...   EXPECT is the exit code that counts as a pass
  local name="$1" expect="$2"; shift 2
  local t0 t1 rc
  t0=$(date +%s.%N)
  (cd "$work/repo" && "$@") >"$work/$name.log" 2>&1
  rc=$?
  t1=$(date +%s.%N)
  if [ "$rc" -eq "$expect" ]; then
    log "$(printf '%-30s %8s s  pass' "$name" "$(secs "$t0" "$t1")")"
  else
    fails=$((fails + 1))
    log "$(printf '%-30s %8s s  FAIL (exit %s)' "$name" "$(secs "$t0" "$t1")" "$rc")"
    tail -n 5 "$work/$name.log" | sed 's/^/    /' | tee -a "$out"
  fi
}

: >"$out"
log "Container drill. Written by scripts/drill/container.sh"
log "date (UTC)   $(date -u +%Y-%m-%dT%H:%M:%SZ)"
log "host         $host ($(uname -sm))"
log "docker       $(docker version --format '{{.Server.Version}}' 2>/dev/null || echo missing)"
log "ref          $ref"
log "build cache  $cache"
log ""

t0=$(date +%s.%N)
git clone --quiet --branch "$ref" "$url" "$work/repo" 2>"$work/clone.log" \
  || git clone --quiet "$url" "$work/repo" 2>>"$work/clone.log"
git -C "$work/repo" checkout --quiet "$ref" 2>>"$work/clone.log"
t1=$(date +%s.%N)
log "commit       $(git -C "$work/repo" rev-parse HEAD)"
log "$(printf '%-30s %8s s' clone "$(secs "$t0" "$t1")")"

# Build, then test, gate and gate-break inside the image with no network.
step make_up 0 make up IMAGE="$image"
grep -E '^[0-9]+ passed|^(gate|gate-break):' "$work/make_up.log" | sed 's/^/    /' | tee -a "$out"
log "    image size $(docker image inspect "$image" --format '{{.Size}}' 2>/dev/null) bytes"

# The container on this checkout: eval writes reports/eval.json in the clone, as the
# host's user, and the gate reads it.
step in_docker_eval_gate 0 make in-docker IMAGE="$image" T="eval gate"
step eval_json_owned_by_host_user 0 test -O reports/eval.json

# The container reaches the host's model endpoint through host.docker.internal. The
# stand-in lists the model and refuses every completion, so the one trial must reach
# the error log and never the cache, as in the model-down drill.
model="$(cd "$work/repo" && docker run --rm --network none -v "$work/repo:/app" "$image" \
  uv run --quiet python -c \
  'from agentgate.version import agent_config, load_spec; print(agent_config(load_spec("v0"))["model"])' \
  2>/dev/null)"
python3 "$here/scripts/drill/standin_ollama.py" "$port" "${model#*/}" 0.0.0.0 &
pid=$!
sleep 1
step trial_reaches_host_endpoint 0 docker run --rm --add-host=host.docker.internal:host-gateway \
  --user "$(id -u):$(id -g)" -e OLLAMA_HOST="http://host.docker.internal:$port" \
  -e GATE_TRIALS=/app/drill-trials -v "$work/repo:/app" "$image" \
  uv run python -m agentgate.runner --version v0 --case FN-01 --seeds 0 --workers 1
kill "$pid" 2>/dev/null
pid=""
step failed_trial_in_error_log 0 test -s drill-trials/v0/FN-01.errors.jsonl
step nothing_cached 0 test ! -e drill-trials/v0/FN-01.jsonl

log ""
log "steps failed: $fails"
exit "$fails"
