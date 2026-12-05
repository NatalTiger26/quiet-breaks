#!/bin/bash
#SBATCH --job-name=gate-scored-ver
#SBATCH --partition=rtx
#SBATCH --qos=course
#SBATCH --account=msai-ai-dl
#SBATCH --gres=gpu:1g.24gb:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH --output=/home/%u/agentgate/logs/%x-%j.out
#SBATCH --error=/home/%u/agentgate/logs/%x-%j.err
# The course guide allows 4 hours per job: about 4 versions at the pilot rate
# (reports/scored_budget.txt). Submit again to go on, since cached trials are skipped, or
# pick the versions: sbatch --export=ALL,VERSIONS="d01_drop_kyc_prompt d02_..." jobs/scored_ver.sh
bash ~/agentgate/jobs/serve_and_run.sh bash ~/agentgate/jobs/scored_ver_body.sh
