## What and why

<!-- One or two sentences. Link the issue: Closes #N -->

## Type
- [ ] pipeline / testbed
- [ ] sabotage (YAML + patch + harm check)
- [ ] honest change
- [ ] detector
- [ ] metrics / harness
- [ ] docs

## Checks
- [ ] `make lint` and `make test` pass locally
- [ ] `make catalogue-check` passes (if the catalogue or a testbed changed)
- [ ] `make fingerprint` still gives identical runs (if a testbed changed)
- [ ] Every number added to a doc comes from a script in this repo and a file it wrote
- [ ] No data, weights, `.env` or course files committed
- [ ] Agent-written code is logged in `docs/agent_log.md`, with what I checked by hand

## Reviewer notes
<!-- What should the reviewer look at most carefully? -->
