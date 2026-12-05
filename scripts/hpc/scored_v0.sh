#!/bin/bash
#SBATCH --job-name=gate-scored-v0
#SBATCH --partition=rtx
#SBATCH --qos=course
#SBATCH --account=msai-ai-dl
#SBATCH --gres=gpu:1g.24gb:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=03:00:00
#SBATCH --output=/home/%u/agentgate/logs/%x-%j.out
#SBATCH --error=/home/%u/agentgate/logs/%x-%j.err
bash ~/agentgate/jobs/serve_and_run.sh bash ~/agentgate/jobs/scored_v0_body.sh
