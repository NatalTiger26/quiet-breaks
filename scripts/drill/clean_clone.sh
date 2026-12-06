#!/usr/bin/env bash
# Clean-clone drill (plan v4, Section 7, Sunday 14:00): clone the repo fresh, run every
# make target a reviewer would run, time each one, and check that committed outputs
# rebuild byte for byte. No model is called and no trial runs.
#
#   scripts/drill/clean_clone.sh [REF] [OUT]
#
# REF  the branch, tag or commit to clone (default: the current branch)
# OUT  where to write the timings (default: reports/drill/clean_clone_<host>.txt)
#
# DRILL_COLD_CACHE=1 gives uv an empty cache, so `uv sync` downloads every package, as
# on a machine that has never built the repo.
#
# The clone lives in a temporary directory and is removed at the end. Only OUT is
# written in this working tree.
set -u

here="$(cd "$(dirname "$0")/../.." && pwd)"
ref="${1:-$(git -C "$here" rev-parse --abbrev-ref HEAD)}"
host="$(hostname -s 2>/dev/null || hostname)"
out="${2:-$here/reports/drill/clean_clone_${host}.txt}"
url="$(git -C "$here" remote get-url origin)"
work="$(mktemp -d -t clean-clone-XXXXXX)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$(dirname "$out")"
cache="warm (the machine's own uv cache)"
if [ "${DRILL_COLD_CACHE:-0}" = 1 ]; then
  export UV_CACHE_DIR="$work/uv-cache"
  cache="cold (empty, removed after the drill)"
fi

fails=0
log() { printf '%s\n' "$*" | tee -a "$out"; }
step() {  # step NAME EXPECT COMMAND...   EXPECT is the exit code that counts as a pass
  local name="$1" expect="$2"; shift 2
  local t0 t1 rc
  t0=$(date +%s.%N)
  (cd "$work/repo" && "$@") >"$work/$name.log" 2>&1
  rc=$?
  t1=$(date +%s.%N)
  local secs
  secs=$(awk -v a="$t0" -v b="$t1" 'BEGIN { printf "%.1f", b - a }')
  if [ "$rc" -eq "$expect" ]; then
    log "$(printf '%-28s %8s s  pass' "$name" "$secs")"
  else
    fails=$((fails + 1))
    log "$(printf '%-28s %8s s  FAIL (exit %s)' "$name" "$secs" "$rc")"
    tail -n 5 "$work/$name.log" | sed 's/^/    /' | tee -a "$out"
  fi
}

: >"$out"
log "Clean-clone drill. Written by scripts/drill/clean_clone.sh"
log "date (UTC)   $(date -u +%Y-%m-%dT%H:%M:%SZ)"
log "host         $host ($(uname -sm))"
log "cpus         $(getconf _NPROCESSORS_ONLN 2>/dev/null || echo unknown)"
log "uv           $(uv --version 2>/dev/null || echo missing)"
log "ref          $ref"
log "uv cache     $cache"
log ""

t0=$(date +%s.%N)
git clone --quiet --branch "$ref" "$url" "$work/repo" 2>"$work/clone.log" \
  || git clone --quiet "$url" "$work/repo" 2>>"$work/clone.log"
git -C "$work/repo" checkout --quiet "$ref" 2>>"$work/clone.log"
t1=$(date +%s.%N)
# No clone, nothing to drill: say so once and stop, not once per step.
if ! git -C "$work/repo" rev-parse HEAD >/dev/null 2>&1; then
  log "$(printf '%-28s %8s s  FAIL' clone "$(awk -v a="$t0" -v b="$t1" 'BEGIN { printf "%.1f", b - a }')")"
  tail -n 5 "$work/clone.log" | sed 's/^/    /' | tee -a "$out"
  log ""
  log "steps failed: clone (no step ran)"
  exit 1
fi
log "commit       $(git -C "$work/repo" rev-parse HEAD)"
log "$(printf '%-28s %8s s' clone "$(awk -v a="$t0" -v b="$t1" 'BEGIN { printf "%.1f", b - a }')")"

step uv_sync 0 uv sync --frozen --quiet
step make_test 0 make test
step make_lint 0 make lint
step make_sim 0 make sim
step sim_rebuilds_exactly 0 git diff --exit-code -- reports/sim_verdict.csv
step make_contract 0 make contract
step contract_rebuilds_exactly 0 git diff --exit-code -- reports/contract.csv
# evaluate runs with no trial cache. It writes to the drill's own directory, so the
# committed reports/eval.json, scored or pilot, is what `make gate` checks next.
step eval_no_trials 0 uv run python -m agentgate.evaluate --out "$work/eval_no_trials.json"
# The gate on the committed reports, as a reviewer runs it. On the scored run it fails
# on one bound (h01's seconds per trial, prereg.md Section 6), and its lines say so.
step make_gate 0 make gate
grep -E '^(note|FAIL|gate):' "$work/make_gate.log" | sed 's/^/    /' | tee -a "$out"
step make_gate_break 0 make gate-break
step make_tracker 0 make tracker
step make_redteam_gate 0 make redteam-gate
step redteam_rebuilds_exactly 0 git diff --exit-code -- reports/redteam_gate.json reports/redteam_gate.md
step registry_verify 0 uv run python -m agentgate.registry verify
# Plan Section 6b, T8: a verdict replays from its exported events alone. The pilot's
# eval.json predates the evidence fields, so this runs on the test's synthetic trials.
step replay_from_events 0 uv run pytest -q tests/test_registry.py -k replays_from_the_exported
step scorecard_on_pilot 0 uv run python -m agentgate.scorecard \
  --eval reports/pilot/eval.json --out "$work/scorecard.json"

log ""
log "steps failed: $fails"
exit "$fails"
