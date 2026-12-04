# Contributing

Read `CLAUDE.md` first. The rules there apply to people and agents alike.

## Branches

- Never commit to `main` directly. `main` is protected.
- Branch name: `<initials>/<topic>`, lower case, hyphens.
  - Ajay Sharma: `as/agent-gate-build`
  - Ajay Choudhary: `ac/registry`

## Commits

- One logical change per commit.
- Subject line in the imperative, at most 72 characters, with a scope prefix:
  `runner: cache trials by seed`, `cases: freeze the finance set`,
  `verdict: Holm across slices`, `docs: prereg draft`.
- The body says why, not what.
- If a coding agent wrote the change, add an entry to `docs/agent_log.md` in
  the same pull request.

## Pull requests

- Open a pull request into `main` and fill in the template.
- One approving review from the other team member is required.
- CI (ruff and pytest) must pass.
- The reviewer checks that every new number in a doc points to a script and an
  output file.
