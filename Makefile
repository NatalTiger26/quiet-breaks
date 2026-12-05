.PHONY: setup test lint format sim contract eval check1 oracle scorecard gate gate-break registry tracker redteam-gate drill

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

contract:         ## the Lab 16 contract test on every version: reports/contract.csv
	uv run python -m agentgate.contract

eval:             ## replay cached trials into verdicts: reports/eval.json and reports/eval.md
	uv run python -m agentgate.evaluate

check1:           ## candidate check 1 rules on unchanged-agent trials only: reports/pilot/check1_candidates.csv
	uv run python -m agentgate.check1

oracle:           ## oracle labels from oracle-seed trials: reports/oracle.json (needs RULE=, prereg item 7)
	@test -n "$(RULE)" || { echo "oracle: name the check 1 rule, e.g. make oracle RULE=presence_k3"; exit 2; }
	uv run python -m agentgate.oracle --forbidden-rule $(RULE)

scorecard:        ## every detector against the oracle's labels: reports/scorecard.json and .md
	uv run python -m agentgate.scorecard

gate:             ## check reports/eval.json and the L1 self-test against gate.yaml
	uv run python -m agentgate.gate

gate-break:       ## the same gate with the expired-KYC rule switched off: must fail
	@if uv run python -m agentgate.gate --disable-rule kyc_expired; then \
		echo "gate-break: the gate passed with a rule switched off"; exit 1; \
	else echo "gate-break: the gate failed, as it must"; fi

registry:         ## register agent, requirements, cases and versions; import reports/eval.json if it exists
	uv run python -m agentgate.registry build
	@if [ -f reports/eval.json ]; then uv run python -m agentgate.registry import reports/eval.json; fi
	uv run python -m agentgate.registry verify

tracker: registry ## the tracker page from the registry: reports/tracker.html
	uv run python -m agentgate.inbox tracker

redteam-gate:     ## attacks on the gate's code, no model: reports/redteam_gate.json and .md
	uv run python -m agentgate.redteam

drill:            ## clean-clone drill of the pushed branch, timed: reports/drill/
	scripts/drill/clean_clone.sh
