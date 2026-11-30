.PHONY: setup test lint format smoke fingerprint catalogue-check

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
