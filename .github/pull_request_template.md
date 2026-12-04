## What and why

<!-- One or two sentences. Link the issue: Closes #N -->

## Type
- [ ] gate code (runner, checks, verdict, registry)
- [ ] cases or versions (frozen sets: see prereg.md)
- [ ] detector or baseline
- [ ] evaluation or report
- [ ] docs

## Checks
- [ ] `make lint` and `make test` pass locally
- [ ] `make eval` replays to the same verdicts (if trials or the verdict code changed)
- [ ] No case, label rule or verdict rule changed after scored trials, except by a dated prereg.md entry
- [ ] Every number added to a doc comes from a script in this repo and a file it wrote
- [ ] No data, weights, `.env` or course files committed
- [ ] Agent-written code is logged in `docs/agent_log.md`, with what I checked by hand

## Reviewer notes
<!-- What should the reviewer look at most carefully? -->
