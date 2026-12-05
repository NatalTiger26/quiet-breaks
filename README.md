# Agent regression gate

A regression gate for AI agents. It reads agents and never writes them.

For every new version of an agent (an author's edit, a tool change or a model
upgrade), the gate does three things:

1. It runs the affected test cases several times against stubbed tools, beside the
   old version.
2. It decides in code whether the version **regressed**, **held**, **improved**
   or is **not sure**.
3. It puts the verdict in the author's inbox, with the transcripts and the
   recorded tool calls as evidence.

The capstone runs it on the finance agent from course Labs 16 and 17.

- **Plan.** `docs/planning/agent_gate/agent_regression_gate.html`, v4. Open it in a
  browser. Its change log is `CHANGES.md`.
- **Pre-registration.** `prereg.md`, a draft until both of us sign it.
- **How the parts fit.** `docs/architecture.md`.
- **Working rules.** `CLAUDE.md`, which applies to people and agents.
- **Course files.** `packs/` and `labs/` are copied from the course, unchanged
  (`PROVENANCE.md`).
- **Before this.** Quiet Breaks, our study of silent sabotage in ML pipelines, is
  archived at tag `quiet-breaks-final` (`archive/README.md`).

```
make setup
make test
make sim
make tracker    # registry, inbox and coverage: reports/tracker.html
make demo       # the gate deciding live in a browser, offline (docs/demo.md)
                # on Windows: demo.cmd
```

## On a second machine

Both ways start from a clean clone. Neither needs a model.

- **Native.** `make setup`, then `make test`, `make eval`, `make gate` and
  `make gate-break`.
- **In a container.** `make up` builds the gate's image from `uv.lock` and runs
  `make test`, `make gate` and `make gate-break` in it with no network.
  `make in-docker T="eval gate"` runs any targets in the image on this checkout, and
  files it writes belong to you. Ollama stays native on the host (`CLAUDE.md`
  rule 4). The container reaches it at `http://host.docker.internal:11434`, and
  `DOCKER_OLLAMA` changes that. Behind a TLS-inspecting proxy, pass its CA:
  `make up DOCKER_BUILD_FLAGS="--secret id=ca,src=/path/to/ca.pem"`.

`make drill` times the native path and `make drill-container` times the container
path. Each writes its report to `reports/drill/`. On the Mac, run either through
`scripts/dev/gentle.sh`.
