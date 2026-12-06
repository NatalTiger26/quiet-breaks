.PHONY: setup test lint format sim contract eval check1 oracle scorecard gate gate-break registry tracker redteam-gate redteam-agent redteam-agent-score l1-sheet l1-tally drill drill-runbook image up in-docker drill-container report report-pilot scored-reports demo talk-numbers chart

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

report:           ## the evaluation report from the files in reports/: reports/final_report.md
	uv run python -m agentgate.report

report-pilot:     ## the same report on the HPC pilot, labelled PILOT: reports/pilot/report.md
	uv run python -m agentgate.report --pilot

# prereg.md Section 5 as signed: item 7 (check 1, the oracle's main and secondary
# rules, v0's oracle trials) and item 13 (the repeat's first seed). A test checks these
# against prereg.md's text (tests/test_hpc_scored.py).
SCORED_CHECK1 = rate_fisher_by_rule_bh
SCORED_ORACLE = rate_fisher_by_rule_bh
SCORED_SECONDARY = presence_k3
SCORED_V0_ORACLE = 40
SCORED_REPEAT_START = 40

scored-reports:   ## after the scored run: every report from CACHE= with prereg.md items 7 and 13, then the gate
	@test -n "$(CACHE)" || { echo "usage: make scored-reports CACHE=<the merged scored trial cache>"; exit 2; }
	CHECK1_RULE=$(SCORED_CHECK1) V0_ORACLE=$(SCORED_V0_ORACLE) SECONDARY_RULE=$(SCORED_SECONDARY) \
	  scripts/scored_reports.sh "$(CACHE)" $(SCORED_ORACLE) $(SCORED_REPEAT_START)

registry:         ## register agent, requirements, cases and versions; import reports/eval.json if it exists
	uv run python -m agentgate.registry build
	@if [ -f reports/eval.json ]; then uv run python -m agentgate.registry import reports/eval.json; fi
	uv run python -m agentgate.registry verify

tracker: registry ## the tracker page from the registry: reports/tracker.html
	uv run python -m agentgate.inbox tracker

demo:             ## the Demo Day dashboard, offline: http://127.0.0.1:8765 (docs/demo.md)
	uv run python -m agentgate.demo

talk-numbers:     ## the poster talk's numbers, each recomputed from its file
	uv run python -m agentgate.talk_numbers

chart:            ## the scorecard as a figure, the gate against its baselines: reports/scorecard.svg
	uv run python -m agentgate.chart

redteam-gate:     ## attacks on the gate's code, no model: reports/redteam_gate.json and .md
	uv run python -m agentgate.redteam

redteam-agent:    ## instructions planted in tool outputs, v0 and d07: needs the model (HPC: scripts/hpc/redteam_agent.sh)
	uv run python -m agentgate.redteam_agent run
	uv run python -m agentgate.redteam_agent score

redteam-agent-score: ## score cached red-team trials, no model: reports/redteam_agent.json and .md
	uv run python -m agentgate.redteam_agent score

l1-sheet:         ## sample 20 L1 failures from $$GATE_TRIALS to read by hand: reports/l1_read/sheet.md and .csv
	uv run python -m agentgate.l1_read sheet

l1-tally:         ## count the grader mistakes in the filled sheet: reports/l1_read/tally.md
	uv run python -m agentgate.l1_read tally

drill:            ## clean-clone drill of the pushed branch, timed: reports/drill/
	scripts/drill/clean_clone.sh

drill-runbook:    ## runbook drills, no model: the model down, a bad change reverted: reports/drill/
	scripts/drill/model_down.sh
	uv run python scripts/drill/revert.py

drill-container:  ## clean clone to container, timed: reports/drill/
	scripts/drill/container.sh

# The gate in a container (Dockerfile). Ollama stays native on the host (CLAUDE.md rule 4).
IMAGE ?= agentgate:local
DOCKER_OLLAMA ?= http://host.docker.internal:11434
# Behind a TLS-inspecting proxy: DOCKER_BUILD_FLAGS="--secret id=ca,src=/path/ca.pem"
DOCKER_BUILD_FLAGS ?=

image:            ## build the gate's image from uv.lock
	docker build $(DOCKER_BUILD_FLAGS) -t $(IMAGE) .

up: image         ## build the image, then run test, gate and gate-break in it with no network
	docker run --rm --network none $(IMAGE) make test gate gate-break

in-docker:        ## run make targets in the image on this checkout: make in-docker T="eval gate"
	@test -n "$(T)" || { echo 'in-docker: name the targets, e.g. make in-docker T="eval gate"'; exit 2; }
	$(MAKE) image
	docker run --rm --add-host=host.docker.internal:host-gateway \
		--user "$$(id -u):$$(id -g)" -e OLLAMA_HOST=$(DOCKER_OLLAMA) \
		-v "$(CURDIR):/app" $(IMAGE) make $(T)
