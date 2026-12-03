#!/bin/bash
# Answer a prompts file with one pinned Hugging Face model on a 48 GB GPU slice.
#
#   sbatch --export=ALL,MODEL=<repo>,REVISION=<sha>,JOB=<dir>,MAXTOK=256 run.sbatch
#
# JOB is a directory under ~/quiet-breaks-hpc/ holding prompts.jsonl. Answers go to
# JOB/answers.jsonl. The job resumes if resubmitted. Weights were downloaded to
# /scratch by a separate job, so this one runs offline.
#SBATCH --job-name=qb-llm
#SBATCH --account=msai-ai-dl
#SBATCH --qos=course
#SBATCH --partition=rtx
#SBATCH --gres=gpu:2g.48gb:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=48G
#SBATCH --time=04:00:00
#SBATCH --output=logs/%x-%j.out
#SBATCH --error=logs/%x-%j.err
set -euo pipefail
module load python/3.15.5
source ~/envs/qb/bin/activate
export HF_HOME=/scratch/$USER/hf
export HF_HUB_OFFLINE=1
export HF_HUB_DISABLE_TELEMETRY=1
cd ~/quiet-breaks-hpc
echo "job $SLURM_JOB_ID on $(hostname) at $(date)"
nvidia-smi --query-gpu=name,memory.total --format=csv
python hf_batch.py --model "$MODEL" --revision "$REVISION" \
  --prompts "$JOB/prompts.jsonl" --out "$JOB/answers.jsonl" --max-new-tokens "${MAXTOK:-256}"
echo "done at $(date)"
