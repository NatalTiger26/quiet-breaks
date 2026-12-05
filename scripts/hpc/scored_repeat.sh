#!/bin/bash
#SBATCH --job-name=gate-scored-repeat
#SBATCH --partition=rtx
#SBATCH --qos=course
#SBATCH --account=msai-ai-dl
#SBATCH --gres=gpu:1g.24gb:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH --output=/home/%u/agentgate/logs/%x-%j.out
#SBATCH --error=/home/%u/agentgate/logs/%x-%j.err
# The repeat detection run (prereg.md item 13), on seeds the signed prereg names:
#   sbatch --export=ALL,REPEAT_START=40 jobs/scored_repeat.sh
#   sbatch --export=ALL,REPEAT_START=40,VERSIONS="h01_unchanged_rerun d01_..." jobs/scored_repeat.sh
# Submit it again to go on, since cached trials are skipped.
bash ~/agentgate/jobs/serve_and_run.sh bash ~/agentgate/jobs/scored_repeat_body.sh
