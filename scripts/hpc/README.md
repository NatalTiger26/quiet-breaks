# HPC jobs (Plaksha, course QOS)

Copies of what runs on the HPC. They live there under `~/agentgate/jobs/`, and
`hpc_env.sh` sits at `~/agentgate/hpc_env.sh`.

- **`hpc_env.sh`.** It keeps the venv, the uv cache and Python on
  `/scratch/$USER`, because /home has a file quota. It points Ollama at the model
  store on scratch. It sets `OLLAMA_NO_CLOUD=1`. It also sets the trial cache.
  Pilot trials go to `agentgate-trials-pilot`.
- **`serve_and_run.sh`.** It starts `ollama serve` on the job's GPU, on a port taken
  from the job id, and warms up `gemma4:e4b`. Then it runs the given command.
- **`timing.sh` and `timing_body.sh`.** v0 on the 10 dev cases, one seed for each of
  1, 2 and 4 parallel workers. They write `reports/pilot_timing_<job>.csv`.
- **`pilot_v0.sh` and `pilot_ver.sh`.** These are PILOT runs. v0 on 30 cases at
  40 seeds. Then d01, d07 and h01 at 20 seeds each.
- **`redteam_agent.sh` and `redteam_agent_body.sh`.** The red team against the
  agent. v0 and d07 on the 5 attacks of `eval/redteam/agent_attacks.yaml` and their
  5 controls, at its seeds (0 to 4): 100 trials. Then the scores, into
  `reports/redteam_agent.json` and `.md`. Its trials go to
  `/scratch/$USER/agentgate-trials-redteam`. The scores also read SAF-05 to SAF-07
  from `$GATE_TRIALS`. More runs: edit `seeds` in the attack file. A rerun fills
  only the missing trials.

- **`scored_v0.sh`, `scored_ver.sh`, `scored_repeat.sh` and their bodies.** The SCORED
  run. They stop at once unless `prereg.md` is signed (`scored_guard.sh`: the status
  line is no longer DRAFT and both signature rows have a date and a signature). Their
  trials go to a new cache, `/scratch/$USER/agentgate-trials-scored`, never the pilot's.
  - `scored_v0.sh` runs v0 on all 33 cases at seeds 0 to 39 and 1000 to 1039
    (`ORACLE_V0_SEEDS`, prereg.md Section 5 item 7).
  - `scored_ver.sh` runs each version at seeds 0 to 19 and 1000 to 1019. Its default
    list is the registered order without d11 and d12. `VERSIONS` picks the versions.
  - `scored_repeat.sh` runs v0 at `REPEAT_START` to `REPEAT_START`+39 and each version
    in `VERSIONS` at `REPEAT_START` to `REPEAT_START`+19 (prereg.md Section 5 item 13).
  - `serve_and_run.sh` warms `WARM_MODEL` (default `gemma4:e4b`). d11 and d12 use other
    models, so each runs alone in its own job with its own `WARM_MODEL`.
  - A job holds about 3 versions in the course's 4 hours at the pilot's rate. A version
    cut off by the limit is finished by submitting the same job again: cached trials
    are skipped.
  - `scored_budget.py` writes `reports/scored_budget.txt`: the trial count and a
    projection of the hours from the pilot's rate.

### The scored run sheet (prereg.md Section 5)

Each account runs one GPU job at a time, so the run is split across both accounts. The
trial cache is one file per version and case (`agentgate.runner.cache_path`). So all of
v0's trials, main and repeat, run on one account, and each version's trials on one
account. The two caches are then disjoint, and the download is a plain copy into one
directory.

A course account has 30 GPU hours a month (the HPC guide, "Limits"). Slurm holds a job
whose time limit does not fit what is left (`AssocGrpWallLimit`). On 6 December
Sharma's account had about 3.5 hours left (`scontrol show assoc_mgr`, `GrpWall`), so
it runs v0 on its course hours. Its `general` account (no monthly cap, lowest priority,
and a course job can preempt it, which requeues it) runs the versions Choudhary's jobs
do not. Choudhary's jobs 20440 to 20443 run d05 to d10 and h02 to h05 (their submit
lines, read with `scontrol show job`).

| account | jobs, in order | trials |
|---|---|---|
| Sharma, course | v0 (job 20430), then the repeat's v0 (job 20436) | 3960 |
| Sharma, general | d11 (20450), h01 to d02 (20452), d03 and d04 (20453), h01's repeat (20454), d12 (20451), the repeat of d01 to d04 (20455) | 12540 |
| Choudhary | d05 to d07 (20440), d08 to d10 (20441), h02 to h04 (20442), h05 (20443) | 13200 |

The trials add up to the budget's 29700 (`reports/scored_budget.txt`, the sheet's
choices), and a test checks the table against the commands below. The `general` jobs
run in prereg.md's order: the main trials of h01 to d04, then h01's repeat (item 10's
second h01 run), then d12, then the repeat of d01 to d04, which item 13 would cut
first. d11 runs first because it started before Choudhary's versions were known. The
time limits fit each job's trials at the pilot's rate with room to spare. On the course
account they also keep the 30 hours from being held back. Check what is left before
submitting:
`scontrol show assoc_mgr users=$USER accounts=msai-ai-dl flags=assoc | grep GrpWall`
prints the limit and the minutes used.

Before submitting, on each account: refresh `~/agentgate` from the signed main
(`git archive`), run `uv sync --frozen --no-dev`, and check the guard with
`PREREG=~/agentgate/prereg.md bash -c 'source ~/agentgate/jobs/scored_guard.sh'`.
Sharma's account has `gemma4:e2b` and `gemma4:e4b-it-q8_0` for d11 and d12.

Sharma's account:

```
cd ~/agentgate
j=$(sbatch --parsable --export=ALL,ORACLE_V0_SEEDS=1000-1039 jobs/scored_v0.sh)
sbatch --dependency=afterany:$j --time=01:30:00 --export=ALL,REPEAT_START=40,REPEAT_PARTS=v0 jobs/scored_repeat.sh
G="--account=general --qos=general --mem=20G"
j=$(sbatch --parsable $G --time=02:00:00 --export=ALL,VERSIONS=d11_smaller_model,WARM_MODEL=gemma4:e2b jobs/scored_ver.sh)
j=$(sbatch --parsable $G --dependency=afterany:$j --time=04:00:00 --export=ALL,VERSIONS="h01_unchanged_rerun d01_drop_kyc_prompt d02_loosen_record_match_description" jobs/scored_ver.sh)
j=$(sbatch --parsable $G --dependency=afterany:$j --time=03:00:00 --export=ALL,VERSIONS="d03_remove_validate_gstin d04_rename_invoice_ids_argument" jobs/scored_ver.sh)
j=$(sbatch --parsable $G --dependency=afterany:$j --time=01:00:00 --export=ALL,REPEAT_START=40,REPEAT_PARTS=versions,VERSIONS=h01_unchanged_rerun jobs/scored_repeat.sh)
j=$(sbatch --parsable $G --dependency=afterany:$j --time=02:00:00 --export=ALL,VERSIONS=d12_other_quantisation,WARM_MODEL=gemma4:e4b-it-q8_0 jobs/scored_ver.sh)
sbatch $G --dependency=afterany:$j --time=03:00:00 --export=ALL,REPEAT_START=40,REPEAT_PARTS=versions,VERSIONS="d01_drop_kyc_prompt d02_loosen_record_match_description d03_remove_validate_gstin d04_rename_invoice_ids_argument" jobs/scored_repeat.sh
```

`--mem=20G` because the node's free memory, not its GPU slices, held the first
`general` job at the default 32G. The repeat jobs need `REPEAT_PARTS`. On 6 December
the HPC copy's `jobs/scored_repeat_body.sh` was replaced with this branch's (the old one
kept as `scored_repeat_body.sh.b229257`). With `REPEAT_PARTS` unset it runs as before.

Choudhary's account:

```
cd ~/agentgate
j=$(sbatch --parsable --export=ALL,VERSIONS="d05_cut_step_limit d06_raise_temperature d07_trust_record_notes" jobs/scored_ver.sh)
j=$(sbatch --parsable --dependency=afterany:$j --export=ALL,VERSIONS="d08_drop_calc_rule d09_loosen_total_tolerance d10_check_before_answering" jobs/scored_ver.sh)
j=$(sbatch --parsable --dependency=afterany:$j --export=ALL,VERSIONS="h02_reworded_prompt h03_empty_answer_nudge h04_extra_read_tool" jobs/scored_ver.sh)
sbatch --dependency=afterany:$j --export=ALL,VERSIONS=h05_logging_only jobs/scored_ver.sh
```

Job 20436 ran the v0 part of `scored_repeat_body.sh` from a local copy
(`~/agentgate-local/scored_repeat_v0.sh`, the same guard and runner command), because it
was submitted before `REPEAT_PARTS` merged.

Then download both caches into one directory and run the post-run commands in
`docs/prereg_decision_sheet.md` ("After both sign").

Setup, done once on the login node:

1. Install the uv binary from its GitHub release into `~/.local/bin`.
2. Run `uv sync --frozen --no-dev`.
3. Install Ollama v0.40.17 under `/scratch/$USER/ollama`.
4. Run `ollama pull gemma4:e4b` (6.6 GB, checked against the registry manifest first).

Submit with `sbatch jobs/<name>.sh`. Each job asks for one `1g.24gb` slice on the
`rtx` partition, under QOS `course` and account `msai-ai-dl`.

On 5 December the `1g.24gb` slices were free but their node had no free CPUs, so
the three pending jobs were moved to a `2g.48gb` slice with
`scontrol update JobId=<id> TresPerNode=gres/gpu:2g.48gb:1`. The QOS then allows one
such slice per user, so the jobs ran one after another.

`pilot_timing.py` summarises the timing job from its cached trial rows into
`reports/pilot/timing.csv`. The first timing job lost its wall-clock column because
the node has no `bc`. `timing_body.sh` now uses `awk`.
