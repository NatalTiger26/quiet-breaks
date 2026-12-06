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
# SECONDARY_RULE  a secondary oracle label's rule (prereg.md item 7: presence_k3). Its
#               oracle and scorecard go to reports/oracle_<rule>.json and
#               scorecard_<rule>.json, and the report shows it beside the main label.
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
  echo "+ $*" >&2  # stderr, so a step whose output goes to /dev/null still shows
  nice -n 10 "$@"
}

# The cache first (agentgate.cachecheck). An unreadable line or a duplicate trial stops
# the run before any report. The rest is listed, not fatal: missing trials (prereg.md
# item 13's cut order allows some, and the oracle check at the end decides), and a
# version whose weights or settings differ from v0's, which `evaluate` calls
# "not compared", as prereg.md registers. Its report, with each version's model and
# digest from the trial rows, is saved as reports/scored_cachecheck.json.
if [ "${PILOT:-0}" != 1 ]; then
  run uv run python -m agentgate.cachecheck "$cache" --partial --json reports/scored_cachecheck.json
fi

# The oracle first. It reads only its own trials, and `evaluate` joins
# reports/oracle.json's labels into each version of eval.json when the file exists.
run uv run python -m agentgate.oracle --forbidden-rule "$rule" --v0-oracle-seeds "${V0_ORACLE:-20}"
if [ -n "${SECONDARY_RULE:-}" ]; then
  second="reports/oracle_${SECONDARY_RULE}.json"
  run uv run python -m agentgate.oracle --forbidden-rule "$SECONDARY_RULE" \
    --v0-oracle-seeds "${V0_ORACLE:-20}" --out "$second" >/dev/null
fi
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
sec=()
if [ -n "${SECONDARY_RULE:-}" ]; then
  run uv run python -m agentgate.scorecard --oracle "$second" ${rep[@]+"${rep[@]}"} \
    --out "reports/scorecard_${SECONDARY_RULE}.json" >/dev/null
  sec=(--secondary "$second")
fi
run uv run python -m agentgate.scorecard ${rep[@]+"${rep[@]}"} >/dev/null
run uv run python -m agentgate.report ${sec[@]+"${sec[@]}"} >/dev/null
echo "scored_reports: reports/eval.json, oracle.json, scorecard.json and final_report.md written"
# The gate and the completeness check both run, so a failing gate still shows what the
# oracle labelled. Either one failing makes the exit status 1.
status=0
echo "+ make gate" >&2
if make -s gate; then
  echo "scored_reports: the gate passes"
else
  echo "scored_reports: the gate FAILS (see above)"
  status=1
fi
# A scored gate with no oracle labels passes with its defect bounds skipped. So a
# scored run must label versions, with v0 complete. A version left out (prereg.md
# item 13's cut order allows d12 and d11) is listed, not fatal.
if [ "${PILOT:-0}" != 1 ]; then
  if ! uv run python -c '
import json, sys
d = json.load(open("reports/oracle_detail.json", encoding="utf-8"))
miss, lab = d["v0_cases_missing"], d["labelled"]
print(f"scored_reports: the oracle labels {len(lab)} versions")
for name, why in sorted(d["left_out"].items()):
    print(f"scored_reports: left out {name}: {why}")
if miss or not lab:
    print(f"scored_reports: the run is INCOMPLETE: v0 lacks oracle trials on {len(miss)} case(s)")
    sys.exit(1)
'; then
    status=1
  fi
fi
exit $status
