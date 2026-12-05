# ADR 0002. Local models only, pinned by digest

- **Status.** Accepted. R3 leaves no other option for the trial firm.
- **Date.** 2026-12-05.
- **Deciders.** Ajay Sharma and Ajay Choudhary (plan v4, Sections 1 and 4).
- **Draft by.** Ajay Choudhary, with a coding agent (`docs/agent_log.md`).

## Context

R3 in the worked example's brief: no data leaves company infrastructure and no
external AI APIs. So the agent's model, and any judge, run locally (Ollama).

A model tag such as `gemma4:e4b` names whatever was pulled under it. Two machines
can serve different weights under one tag. A verdict compares v0's trials with a
new version's trials. If the weights differ, the comparison measures the weights,
not the change.

## Decision

- The agent runs on a local model through Ollama. `OLLAMA_NO_CLOUD=1` in every
  sealed run (CLAUDE.md rule 4).
- Every trial row records the digest Ollama serves for the model
  (`runner.model_digest`), the batch (Slurm job id) and the host.
- `evaluate` refuses to compare two sets of trials whose rows have the same model
  tag but different digests, or different runtime settings. The verdict is then
  "not compared", with the reason (`evaluate.not_comparable`).
- A model upgrade is a version (d11, d12). Its card names the new model, so the
  change detector reports it as kind "model".

## Consequences

Measured:

- The pilot's digest on the HPC account that ran it is recorded in
  `reports/pilot/model_digest.txt`. The pilot's trial rows predate the field and do
  not record it.
- When the endpoint is down before a job, the runner stops at the digest read and
  caches nothing. When it fails during a job, each failed trial goes to an error
  log, never to the cache, and is run again next time. Source:
  `reports/drill/model_down.txt`, written by `scripts/drill/model_down.sh`.

Not measured, and stated as such:

- **The cost in task success against an API model.** The plan quotes "finance local
  0.48 against Gemini 0.80". `docs/planning/agent_gate/CHANGES.md` records that we
  could not find its source. We do not repeat it as a result. We will not measure it
  ourselves on firm data, because R3 forbids the API run.
- **API models cannot be pinned this way.** For a non-Ollama model the digest is
  None, so two runs months apart compare as equal even if the provider changed the
  weights. This matters only outside R3.
- **d11 and d12 need model downloads.** They are not run until someone agrees to the
  download size (`prereg.md` Section 3 item 2).

## Alternatives rejected

- **An API model for the agent or the judge.** Breaks R3.
- **Pin by tag only.** Two accounts can hold two copies under one tag. The digest
  is the only name for the weights that Ollama gives us.
