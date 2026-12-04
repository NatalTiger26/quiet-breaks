# Source in every HPC shell and job: keeps the venv, caches and Python off /home (file quota).
export UV_PROJECT_ENVIRONMENT=/scratch/$USER/agentgate-venv
export UV_CACHE_DIR=/scratch/$USER/uv-cache
export UV_PYTHON_INSTALL_DIR=/scratch/$USER/uv-python
export PATH=$HOME/.local/bin:/scratch/$USER/ollama/bin:$PATH
export OLLAMA_MODELS=/scratch/$USER/ollama/models
export OLLAMA_NO_CLOUD=1
# PILOT cache. Scored trials go to a fresh directory after prereg.md is signed.
export GATE_TRIALS=/scratch/$USER/agentgate-trials-pilot
