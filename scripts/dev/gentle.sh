#!/bin/zsh
# Run a heavy local job without making a 16 GB Mac hang. macOS only.
#
#   scripts/dev/gentle.sh [--free 50] [--gpu] [--ollama MODEL] [--log FILE] -- command args...
#
# --ollama MODEL also unloads that Ollama model whenever the job is paused or
#   stopped. Its memory lives in the Ollama server, so pausing the client alone
#   would not free it.
# Start only when: free memory (memory_pressure) >= --free %, kernel memory
#   pressure normal, other CPU load low, at least DISK_START GiB free on /.
# Run under `taskpolicy -b` (efficiency cores, throttled I/O) and nice 19.
#   This changes scheduling only. Results stay bit-identical.
# Pause (SIGSTOP the job and all its children) when any of:
#   - free memory below PAUSE_PCT, or kernel memory pressure above normal
#   - swap in use grew by more than SWAP_MB since the start or the last resume
#   - load from other processes above (cores - 2) for about a minute
#   - GPU above GPU_PCT for about a minute, unless --gpu says the job uses it
#   - a thermal or performance warning from `pmset -g therm`
# Resume (SIGCONT) when free memory >= RESUME_PCT and every signal is normal.
# Stop for good (SIGTERM, exit 75) below KILL_PCT free memory, at critical
#   memory pressure, or below DISK_STOP GiB free. Our jobs are safe to stop:
#   the run cache only counts a run once its meta.json is written.
# Every 30 s one row of metrics goes to --log (CSV), so a run can be checked
#   afterwards: time, state, free %, pressure level, swap MB, load, other load,
#   job RSS MB, job CPU %, GPU %, disk free GiB.
set -u
FREE=50; USES_GPU=0; MODEL=""; LOG="${TMPDIR:-/tmp}/gentle_metrics.csv"
# Limits can be overridden from the environment, for example in a test.
PAUSE_PCT=${PAUSE_PCT:-35}; RESUME_PCT=${RESUME_PCT:-55}; KILL_PCT=${KILL_PCT:-15}
SWAP_MB=${SWAP_MB:-300}; GPU_PCT=${GPU_PCT:-80}; SUSTAIN=${SUSTAIN:-12}  # 12 checks of 5 s
DISK_START=${DISK_START:-10}; DISK_STOP=${DISK_STOP:-8}
while [[ $# -gt 0 && "$1" != "--" ]]; do
  case "$1" in
    --free) FREE=$2; shift 2;;
    --gpu) USES_GPU=1; shift;;
    --ollama) MODEL=$2; shift 2;;
    --log) LOG=$2; shift 2;;
    *) echo "unknown option $1"; exit 2;;
  esac
done
shift  # the --
NCPU=$(sysctl -n hw.ncpu)

free_pct() { memory_pressure | awk -F': ' '/free percentage/ {gsub("%","",$2); print int($2)}'; }
level() { sysctl -n kern.memorystatus_vm_pressure_level; }  # 1 normal, 2 warn, 4 critical
swap_mb() { sysctl -n vm.swapusage | awk '{gsub("M","",$6); print int($6)}'; }
load1() { sysctl -n vm.loadavg | awk '{print $2}'; }
gpu_pct() { ioreg -r -d 1 -c IOAccelerator | grep -o '"Device Utilization %"=[0-9]*' | head -1 | cut -d= -f2; }
disk_gib() { df -g / | awk 'NR==2 {print $4}'; }
thermal() { pmset -g therm | grep -v '^Note: No' | grep -ci 'warning level'; }  # 0 when none
tree() { local p; for p in $(ps -axo pid=,ppid= | awk -v q=$1 '$2==q {print $1}'); do echo $p; tree $p; done; }
job_ids() { echo $JOB $(tree $JOB); }
job_stat() {  # "<rss MB> <cpu %>" summed over the job tree
  local ids=($(job_ids))
  ps -o rss=,pcpu= -p ${(j:,:)ids} 2>/dev/null | awk '{r+=$1; c+=$2} END {printf "%d %d\n", r/1024, c}'
}
unload() { [[ -n "$MODEL" ]] && curl -s -m 30 localhost:11434/api/generate \
  -d "{\"model\":\"$MODEL\",\"keep_alive\":0}" >/dev/null; }
log() { echo "[gentle $(date +%H:%M:%S)] $*"; }
metric() {  # state free level swap load other rss cpu gpu disk
  echo "$(date +%Y-%m-%dT%H:%M:%S),$1,$2,$3,$4,$5,$6,$7,$8,$9,${10}" >> "$LOG"
}
[[ -s "$LOG" ]] || echo "time,state,free_pct,pressure_level,swap_mb,load1,other_load,job_rss_mb,job_cpu_pct,gpu_pct,disk_free_gib" > "$LOG"

waited=0
until (( $(free_pct) >= FREE && $(level) == 1 && $(disk_gib) >= DISK_START )) \
      && (( $(load1) <= NCPU - 2 )) && (( $(thermal) == 0 )); do
  (( waited % 300 == 0 )) && log "waiting: free $(free_pct)% (need $FREE), level $(level), load $(load1), disk $(disk_gib) GiB"
  sleep 30; waited=$((waited + 30))
done
log "starting: free $(free_pct)%, swap $(swap_mb) MB, load $(load1), gpu $(gpu_pct)%, disk $(disk_gib) GiB. Metrics: $LOG"

# zsh's `wait` can report a stopped-then-continued job wrongly, so the job
# writes its own exit status to a file.
RCFILE=$(mktemp "${TMPDIR:-/tmp}/gentle_rc.XXXXXX")
( taskpolicy -b nice -n 19 "$@"; echo $? > "$RCFILE" ) &
JOB=$!
paused=0; base=$(swap_mb); n=0; busy_cpu=0; busy_gpu=0
while kill -0 $JOB 2>/dev/null; do
  f=$(free_pct); l=$(level); s=$(swap_mb); ld=$(load1); g=$(gpu_pct); d=$(disk_gib); t=$(thermal)
  read rss cpu <<< "$(job_stat)"
  # Load from everything except our job. A paused job adds no CPU.
  other=$(awk -v a=$ld -v b=$cpu 'BEGIN {o=a-b/100; print (o<0?0:o)}')
  (( $(awk -v o=$other -v m=$((NCPU - 2)) 'BEGIN {print (o>m)}') )) && busy_cpu=$((busy_cpu + 1)) || busy_cpu=0
  (( ! USES_GPU && ${g:-0} > GPU_PCT )) && busy_gpu=$((busy_gpu + 1)) || busy_gpu=0
  if (( f < KILL_PCT || l >= 4 || d < DISK_STOP )); then
    kill -CONT $(job_ids) 2>/dev/null
    kill -TERM $(job_ids) 2>/dev/null; unload
    metric stopped $f $l $s $ld $other $rss $cpu ${g:-0} $d
    log "STOPPED: free $f%, level $l, swap $s MB, disk $d GiB. Rerun later, finished work is cached."
    exit 75
  elif (( ! paused )) && (( f < PAUSE_PCT || l > 1 || s - base > SWAP_MB || busy_cpu >= SUSTAIN || busy_gpu >= SUSTAIN || t > 0 )); then
    kill -STOP $(job_ids) 2>/dev/null; unload; paused=1
    log "paused: free $f%, level $l, swap $s MB (start $base), other load $other, gpu ${g:-0}%, thermal $t, job ${rss} MB"
  elif (( paused && f >= RESUME_PCT && l == 1 && t == 0 )) \
       && (( $(awk -v o=$other -v m=$((NCPU / 2)) 'BEGIN {print (o<=m)}') )) \
       && (( USES_GPU || ${g:-0} <= GPU_PCT )); then
    kill -CONT $(tree $JOB) $JOB 2>/dev/null; paused=0; base=$s; busy_cpu=0; busy_gpu=0
    log "resumed: free $f%, swap $s MB"
  fi
  if (( ++n % 6 == 0 )); then
    metric $( (( paused )) && echo paused || echo running ) $f $l $s $ld $other $rss $cpu ${g:-0} $d
    (( n % 60 == 0 && ! paused )) && log "running: free $f%, swap $s MB, job ${rss} MB, cpu ${cpu}%, gpu ${g:-0}%, disk $d GiB"
  fi
  sleep 5
done
wait $JOB 2>/dev/null
rc=$(cat "$RCFILE" 2>/dev/null); rc=${rc:-1}; rm -f "$RCFILE"
unload
log "finished rc=$rc"
exit $rc
