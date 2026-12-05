#!/bin/bash
# Start Ollama on this job's GPU, then run the command given as arguments against it.
# WARM_MODEL is the model to load first (default gemma4:e4b). d11 and d12 use other
# models, so each runs in its own job with its own WARM_MODEL (README, the run sheet).
source ~/agentgate/hpc_env.sh
PORT=$((20000 + SLURM_JOB_ID % 20000))
export OLLAMA_NUM_PARALLEL=${OLLAMA_NUM_PARALLEL:-4} OLLAMA_KEEP_ALIVE=-1
# /v1 ignores a per-request num_ctx (course, Lab 14 CONCEPTS.md), so fix the server default.
export OLLAMA_CONTEXT_LENGTH=${OLLAMA_CONTEXT_LENGTH:-16384}
OLLAMA_HOST=127.0.0.1:$PORT ollama serve > /scratch/$USER/ollama/serve-$SLURM_JOB_ID.log 2>&1 &
SERVE=$!
export OLLAMA_HOST=http://127.0.0.1:$PORT
for i in $(seq 60); do curl -s $OLLAMA_HOST/api/version >/dev/null && break; sleep 2; done
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
t0=$(date +%s)
WARM_MODEL=${WARM_MODEL:-gemma4:e4b}
echo "warm_model $WARM_MODEL"
curl -s $OLLAMA_HOST/api/generate -d "{\"model\":\"$WARM_MODEL\",\"prompt\":\"hi\",\"stream\":false}" | head -c 200; echo
echo "warmup_seconds $(( $(date +%s) - t0 ))"
OLLAMA_HOST=127.0.0.1:$PORT ollama ps
cd ~/agentgate
"$@"
kill $SERVE
