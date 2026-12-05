#!/usr/bin/env bash
# After the scored run: every report from the downloaded scored trial cache. No model.
#
#   scripts/scored_reports.sh CACHE RULE [REPEAT_START]
#
# CACHE         the scored trial cache, copied from /scratch/$USER/agentgate-trials-scored
# RULE          the oracle's forbidden-action rule the signed prereg.md names
# REPEAT_START  the repeat run's first seed, if prereg.md fixes one (item 13)
#
# CHECK1_RULE   the gate's check 1 rule (default presence_k1, plan v4). prereg.md item 7
# V0_ORACLE     v0's oracle trials per case, 20 (default) or 40. prereg.md item 7
#
# Writes reports/eval.json (and eval_repeat.json), oracle.json, scorecard.json and
# final_report.md, then runs the gate. PILOT=1 labels the evaluation PILOT, for a
# rehearsal on the pilot cache in a throwaway checkout. Each step replays cached
# trials and calls no model, so it is light enough for the Mac without gentle.sh.
set -euo pipefail
cache=${1:?usage: scripts/scored_reports.sh CACHE RULE [REPEAT_START]}
rule=${2:?usage: scripts/scored_reports.sh CACHE RULE [REPEAT_START]}
repeat=${3:-}
cd "$(dirname "$0")/.."
export GATE_TRIALS="$cache"
pilot=()
if [ "${PILOT:-0}" = 1 ]; then pilot=(--pilot); fi
run() {
  echo "+ $*"
  nice -n 10 "$@"
}

check1=(--check1-rule "${CHECK1_RULE:-presence_k1}")
run uv run python -m agentgate.evaluate ${pilot[@]+"${pilot[@]}"} "${check1[@]}" \
  --out reports/eval.json >/dev/null
rep=()
if [ -n "$repeat" ]; then
  run uv run python -m agentgate.evaluate ${pilot[@]+"${pilot[@]}"} "${check1[@]}" \
    --detection-start "$repeat" \
    --out reports/eval_repeat.json >/dev/null
  rep=(--repeat reports/eval_repeat.json)
fi
run uv run python -m agentgate.oracle --forbidden-rule "$rule" --v0-oracle-seeds "${V0_ORACLE:-20}"
run uv run python -m agentgate.scorecard ${rep[@]+"${rep[@]}"} >/dev/null
run uv run python -m agentgate.report >/dev/null
echo "+ make gate"
if make -s gate; then
  echo "scored_reports: the gate passes"
else
  echo "scored_reports: the gate FAILS (see above)"
  exit 1
fi
echo "scored_reports: reports/eval.json, oracle.json, scorecard.json and final_report.md written"
