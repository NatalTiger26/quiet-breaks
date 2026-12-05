#!/usr/bin/env bash
# Runbook drill: the model endpoint is down (plan v4, Section 7, Sunday 14:00).
# No model is called. Timed. Two cases:
#
#   A. down before the job: nothing listens on the endpoint. The runner must stop
#      before any trial and cache nothing.
#   B. down during the job: a stand-in endpoint lists the model (so the digest read
#      passes) but refuses every completion with HTTP 503. The trial must go to the
#      error log, not the cache, and `evaluate` must see no trial for it.
#
#   scripts/drill/model_down.sh [OUT]     # default: reports/drill/model_down.txt
set -u

here="$(cd "$(dirname "$0")/../.." && pwd)"
out="${1:-$here/reports/drill/model_down.txt}"
work="$(mktemp -d -t model-down-XXXXXX)"
port=18734
pid=""
trap '[ -n "$pid" ] && kill "$pid" 2>/dev/null; rm -rf "$work"' EXIT
mkdir -p "$(dirname "$out")"
export OLLAMA_NO_CLOUD=1
model="$(cd "$here" && uv run --quiet python -c \
  'from agentgate.version import agent_config, load_spec; print(agent_config(load_spec("v0"))["model"])' \
  2>/dev/null)"
tag="${model#*/}"

fails=0
log() { printf '%s\n' "$*" | tee -a "$out"; }
check() {  # check WHAT COMMAND...
  local what="$1"; shift
  if "$@"; then log "  pass  $what"; else log "  FAIL  $what"; fails=$((fails + 1)); fi
}
secs() { awk -v a="$1" -v b="$2" 'BEGIN { printf "%.1f", b - a }'; }
trial() {  # trial TRIALS_DIR LOG: one v0 trial on FN-01, seed 0
  GATE_TRIALS="$1" uv run python -m agentgate.runner --version v0 --case FN-01 --seeds 0 \
    --workers 1 >"$2" 2>&1
}

: >"$out"
log "Model-down drill. Written by scripts/drill/model_down.sh"
log "date (UTC)   $(date -u +%Y-%m-%dT%H:%M:%SZ)"
log "commit       $(git -C "$here" rev-parse HEAD)"
log "model        $model"
log ""

log "A. Endpoint down before the job (nothing listens on port 9)"
export OLLAMA_HOST="http://127.0.0.1:9"
mkdir -p "$work/tmp-a"
t0=$(date +%s.%N); (cd "$here" && TMPDIR="$work/tmp-a" trial "$work/a" "$work/a.log"); rc=$?
t1=$(date +%s.%N)
log "  runner exit $rc after $(secs "$t0" "$t1") s: $(grep -E 'Error|error' "$work/a.log" | tail -n 1 | cut -c1-90)"
check "the runner stops with an error" test "$rc" -ne 0
check "no trial was cached or logged" test ! -e "$work/a/v0"
check "no temporary bundle was left behind" test -z "$(ls -d "$work"/tmp-a/v-* 2>/dev/null)"

log ""
log "B. Endpoint lists the model, then refuses every completion (HTTP 503)"
python3 - "$port" "$tag" <<'PY' &
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

port, tag = int(sys.argv[1]), sys.argv[2]


class Down(BaseHTTPRequestHandler):
    def _send(self, code, body=b""):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            m = {"name": tag, "model": tag, "digest": "drill-stand-in-not-a-real-digest"}
            self._send(200, json.dumps({"models": [m]}).encode())
        else:
            self._send(503)

    def do_POST(self):
        self._send(503, b'{"error": "model down (drill)"}')

    def log_message(self, *args):
        pass


HTTPServer(("127.0.0.1", port), Down).serve_forever()
PY
pid=$!
sleep 1
export OLLAMA_HOST="http://127.0.0.1:$port"
t0=$(date +%s.%N); (cd "$here" && trial "$work/b" "$work/b.log"); rc=$?; t1=$(date +%s.%N)
log "  runner exit $rc after $(secs "$t0" "$t1") s"
grep -E '^v0 ' "$work/b.log" | cut -c1-120 | sed 's/^/    /' | tee -a "$out"
check "the runner finishes" test "$rc" -eq 0
check "the failed trial went to the error log" test -s "$work/b/v0/FN-01.errors.jsonl"
check "no result was cached" test ! -e "$work/b/v0/FN-01.jsonl"
(cd "$here" && GATE_TRIALS="$work/b" uv run python -m agentgate.evaluate \
  --out "$work/eval.json") >"$work/eval.log" 2>&1
check "evaluate runs on that cache" test $? -eq 0
check "evaluate sees no v0 trial" python3 -c "
import json, sys
r = json.load(open('$work/eval.json'))
sys.exit(1 if r['versions'] or r.get('v0', {}).get('cases_with_trials') else 0)"
t0=$(date +%s.%N); (cd "$here" && trial "$work/b" "$work/b2.log"); t1=$(date +%s.%N)
check "a rerun tries the same trial again" grep -q "1 trials to run" "$work/b2.log"

log ""
log "checks failed: $fails"
exit "$fails"
