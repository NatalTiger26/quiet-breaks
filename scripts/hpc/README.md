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

- **`scored_v0.sh`, `scored_ver.sh` and their bodies.** The SCORED run. They stop at
  once unless `prereg.md` is signed (`scored_guard.sh`: the status line is no longer
  DRAFT and both signature rows have a date and a signature). Their trials go to a
  new cache, `/scratch/$USER/agentgate-trials-scored`, never the pilot's.
  - `scored_v0.sh` runs v0 on all cases at seeds 0 to 39 and 1000 to 1019.
  - `scored_ver.sh` runs each version at seeds 0 to 19 and 1000 to 1019, in the
    registered order, without d11 and d12. A job holds about 4 versions in the
    course's 4 hours. Submit it again to go on: cached trials are skipped.
  - `scored_budget.py` writes `reports/scored_budget.txt`: the trial count and a
    projection of the hours from the pilot's rate.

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
