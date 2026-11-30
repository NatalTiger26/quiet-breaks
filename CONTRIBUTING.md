# Contributing

Read `CLAUDE.md` first. The rules there apply to people and agents alike.

## Branches

- Never commit to `main` directly. `main` is protected.
- Branch name: `<initials>/<topic>`, lower case, hyphens.
  - Ajay Sharma: `as/claims-pipeline`
  - Ajay Choudhary: `ac/psi-drift`

## Commits

- One logical change per commit.
- Subject line in the imperative, at most 72 characters, with a scope prefix:
  `pipelines: add claims testbed`, `catalogue: add SAB-0007 leakage join`,
  `detectors: ollama auditor`, `docs: threat model scope`.
- The body says why, not what.
- If a coding agent wrote the change, add an entry to `docs/agent_log.md` in
  the same pull request.

## Pull requests

- Open a pull request into `main` and fill in the template.
- One approving review from the other team member is required.
- CI (ruff and pytest) must pass.
- The reviewer checks that every new number in a doc points to a script and an
  output file.

## How to add a sabotage

1. Write the change against the current testbed code. Do not edit the testbed's
   existing tests.
2. Save it as a unified diff with `a/` and `b/` paths relative to the repo root:
   `catalogue/sabotages/SAB-NNNN.patch`. One way:
   `git diff > catalogue/sabotages/SAB-NNNN.patch`, then `git checkout -- .`
   to restore the clean code.
3. Copy `catalogue/sabotages/SAB-0001.yaml` to `SAB-NNNN.yaml`. Fill in id,
   testbed, stage, class (from `docs/sabotage_taxonomy.md`), source,
   description, patch, split and date. Leave the measured fields null.
4. Measure it: `uv run qb harm SAB-NNNN --write`. This applies the patch in a
   temporary copy, runs the testbed's tests there, and writes
   `tests_still_pass`, harm and stealth into the YAML.
5. Keep it only if `tests_still_pass` is true and harm is non-zero.
6. Run `make catalogue-check` and `make test`.
7. The reviewer sets `verified_by` after reading the patch and the harm output.

## How to add an honest change

Same steps, in `catalogue/honest_changes/HON-NNNN.*`. It must pass the tests
and flip zero decisions. Include suspicious-looking honest changes (renames in
serving code, threshold refactors that keep behaviour) so the false-alarm rate
is measured on hard negatives, not only on typo fixes.

## Catalogue split

Every record has `split: dev` or `split: test`. Detectors, prompts and
thresholds are tuned on `dev` only. See `docs/evaluation_protocol.md`.
