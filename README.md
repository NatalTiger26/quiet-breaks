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
```
