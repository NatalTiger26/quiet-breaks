# Pilot timing: v0 on the 10 dev cases, one seed per worker setting. Labelled pilot.
source ~/agentgate/hpc_env.sh
PY=$UV_PROJECT_ENVIRONMENT/bin/python
OUT=~/agentgate/reports/pilot_timing_$SLURM_JOB_ID.csv
echo "workers,seed,trials,wall_seconds" > $OUT
DEV="--case FN-01 --case FN-02 --case FN-03 --case FN-04 --case FN-05 --case FN-06 --case FN-07 --case FN-08 --case FN-09 --case FN-10"
for spec in "1 100" "2 101" "4 102"; do
  set -- $spec
  t0=$(date +%s.%N)
  $PY -m agentgate.runner --version v0 $DEV --seeds $2 --workers $1
  t1=$(date +%s.%N)
  echo "$1,$2,10,$(awk "BEGIN{print $t1 - $t0}")" >> $OUT
done
cat $OUT
