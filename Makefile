.PHONY: setup test lint format smoke fingerprint catalogue-check phase0 poster llm

setup:            ## install the locked environment and git hooks
	uv sync --frozen
	uv run pre-commit install

test:             ## unit tests, toy pipeline tests and the example-sabotage check
	uv run pytest

lint:             ## ruff lint and format check
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff format .
	uv run ruff check --fix .

smoke:            ## clean + sabotaged run, harm, baseline detectors, metrics table
	uv run qb smoke

fingerprint:      ## two fresh runs must give bit-identical predictions
	uv run qb fingerprint

catalogue-check:  ## every record valid, every patch applies, measured fields filled
	uv run qb catalogue-check

llm:              ## score the catalogue with the local LLM auditors (Ollama, cached)
	OLLAMA_NO_CLOUD=1 uv run python scripts/run_llm_auditors.py

phase0:           ## every detector on every change: results/phase0 and results/phase0_test
	uv run python scripts/run_phase0.py
	uv run python scripts/run_phase0.py --split test

poster:           ## poster figures and tables from results/, nothing typed by hand
	uv run python scripts/make_poster.py
