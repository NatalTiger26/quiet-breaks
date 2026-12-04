.PHONY: setup test lint format sim contract eval gate gate-break

setup:            ## install the locked environment and git hooks
	uv sync --frozen
	uv run pre-commit install

test:             ## unit tests with a fake model: no LLM calls
	uv run pytest

lint:             ## ruff lint and format check
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff format .
	uv run ruff check --fix .

sim:              ## simulate the verdict rule: reports/sim_verdict.csv
	uv run python sim/verdict_sim.py

contract:         ## the Lab 16 contract test against the finance server
	uv run python labs/lab16/contract_test.py --pack finance
