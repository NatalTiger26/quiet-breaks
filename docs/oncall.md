# On-call notes

For whoever runs the gate when its authors are not around. Each entry says what you
see, what it means and what to do. Commands run from the repo root. Nothing here
changes an agent (R1).

## Where things live

| what | where | in git |
|---|---|---|
| cases, frozen by hash | `cases/finance.jsonl`, `cases/cases.lock` | yes |
| versions (planted edits) | `versions/*.yaml` | yes |
| the verdict rule and bounds | `prereg.md`, `gate.yaml` | yes |
| trial cache | `trials/<version>/<case>.jsonl`, failures in `<case>.errors.jsonl` | no, too large |
| verdicts | `reports/eval.json`, `reports/eval.md` | yes |
| registry, signatures, events | `registry/agentgate.sqlite` | no |
| tracker page | `reports/tracker.html` | yes |

**The registry holds the only copy of every signature.** `make registry` rebuilds the
tables from the repo, but signatures, rejections and retired cases exist only in the
SQLite file. After every signing session, export the events and keep the file:

    uv run python -m agentgate.registry export registry/events-YYYY-MM-DD.jsonl

## `make gate` fails

Read the `FAIL:` lines. Each names one check from `gate.yaml`.

| FAIL line says | what it means | what to do |
|---|---|---|
| `the planted ... match was not caught` | an L1 rule stopped firing | stop. Do not sign anything. Find the commit that changed `l1.py` or the case data. `make gate-break` shows what this failure looks like on purpose |
| `A/A false alarms ... >= limit` | check 2 calls the unchanged agent regressed too often | stop scoring. The pre-registered fallback is the sign-flip test (`l3.py`, `method="signflip"`). Switching needs a dated `prereg.md` entry |
| `check 1 A/A false alarms ... >= limit` | check 1 alarms on rare actions of the unchanged agent | known on the pilot (0.83, `reports/pilot/gate.txt`). The rule is not chosen yet. Do not sign check 1 verdicts until it is |
| `h01_unchanged_rerun was called regressed` or `could not be compared` | the rerun of v0 differs from v0 | the environment drifted. See "not compared" below |
| `confirmed defects missed`, `false greens`, `false alarms`, `not sure` | a Section 6 bound from the oracle's labels | a result, not an outage. Report it as measured. Never tune a bound to pass |
| `s per trial > ...` | a version is over 20% slower than the pilot | check the model digest, `OLLAMA_NUM_PARALLEL` and the host in the trial rows |
| `N agent cases < 30` or `contract cases < 20` | a case file shrank | stop. Cases are never deleted (R2). Find the commit |

`gate: pass` with `note:` lines means checks were skipped for lack of input. On a
clean clone with no trials the gate passes on notes alone. Read the notes before you
quote the pass.

## A verdict says "not compared"

`evaluate` refused to compare the version with v0. The reason names what differs:
the model digest under the same tag, the runtime settings, or a batch that mixes
them. Re-run v0 and the version in one job on one machine, with the same digest.
Do not edit trial rows to make them match.

## A verdict says "not sure"

The data could not tell the versions apart after the last look, or the pooled answer
was held while a slice fell. The registry opens a `not_sure` issue in the author's
inbox. The author signs it with a note. If the author wants more evidence, run more
trials. The verdict rule does not change.

## The model endpoint is down

- **Before a job starts.** The runner stops at the digest read with a connection
  error. It caches nothing and leaves no temporary bundle. Start Ollama and run the
  same command again.
- **During a job.** Each failed trial goes to `trials/<version>/<case>.errors.jsonl`
  and never to the cache. Run the same command again. It runs only the gaps.

Both were drilled with no model (`reports/drill/model_down.txt`,
`scripts/drill/model_down.sh`). An outage cannot turn into a false regression,
because a crashed trial is not a result.

## A scored job was preempted or cut off

A job on the `general` account can be preempted by a course job and requeued, and any
job can reach its time limit. The cached trials stay. The same command, or the requeued
job, runs only the gaps. Check the cache before any report:

    uv run python -m agentgate.cachecheck CACHE --partial

- **An unreadable line.** A trial row cut off mid-write. The runner, `evaluate` and the
  oracle each read every line and stop on it. Run
  `python3 -I scripts/hpc/move_cutoff.py CACHE VERSION...`. It moves a cut-off last
  line into `<case>.cutoff.txt` beside the file and keeps it there. Then run the job
  again, which runs that trial again. An unreadable line anywhere else stops the
  script with nothing changed: read it by hand. Never edit a whole row. The side file
  must not end in `.jsonl`, because `agentgate.check1` and `agentgate.l1_read` read
  every `.jsonl` file in a version's folder.
- **A duplicate trial.** Two jobs ran one version, which the run sheet forbids
  (`scripts/hpc/README.md`). Each row names its job (`batch`). Find out why before
  removing anything, and record what you removed in `docs/agent_log.md`.
- **An error no later trial replaced.** Run the job again.
- **Not comparable.** See "A verdict says "not compared"" above.

Two accounts' caches are joined with `agentgate.cachecheck --merge A B --out OUT`. It
refuses a file both hold unless the two are the same bytes.

## A version that regressed shipped, and its author reverts it

- Register the revert like any other version: edits that undo the change. An exact
  revert has the last good version's card digest, and its change kinds are empty on
  the tracker. If any kind shows, the revert is not exact. Read the diff.
- The gate does not reuse the old version's trials for a revert. It runs trials as
  for any version. Expect a verdict in minutes, not seconds: the drill projects the
  time from the pilot's measured rate (`reports/drill/revert.txt`,
  `uv run python scripts/drill/revert.py`).
- Until that verdict is signed, the revert is unchecked, like any version.

## `make registry` or `registry verify` fails

- **Hash chain broken.** The events table was changed outside the registry code. Do not sign. Compare
  `registry export` with the last exported events file to find the first bad event.
- **A verdict is disputed.** Replay it from the exported events alone:
  `uv run python -m agentgate.registry replay registry/events-YYYY-MM-DD.jsonl`.
  It checks the chain, recomputes every verdict with the verdict rule and names any
  that do not match.
- **A write was refused** (`IntegrityError`). That is a rule working: cases are
  never deleted, recorded rows never change, a retired case needs an author and a
  reason. Read the message. Do not drop the trigger.

## `load_cases` refuses the case file

The file's sha256 no longer matches `cases/cases.lock`. A case changed after the
freeze. Changing a case after scored trials needs a new, dated `prereg.md` entry.
Updating the lock alone is not the fix.

## A clean clone fails

Run `make drill`. It clones the pushed branch into a temporary directory, runs every
target a reviewer runs, times each one and names the step that failed
(`scripts/drill/clean_clone.sh`, last report in `reports/drill/`).

## The container fails

- **`make up` fails at the build.** Read the first `ERROR` line. A TLS error means a
  proxy that inspects TLS: pass its CA with
  `DOCKER_BUILD_FLAGS="--secret id=ca,src=/path/to/ca.pem"`. "No matching
  distribution" means the build cannot reach PyPI or the firm's mirror.
- **`make up` fails at a test.** The same tests pass natively (`make test`). If they
  pass natively and fail in the image, the image is stale or `uv.lock` changed.
  Run `make image` again.
- **A trial in the container cannot reach the model.** The container calls
  `http://host.docker.internal:11434`. On Linux, Ollama must listen on an address the
  container can reach, not only on 127.0.0.1. `make drill-container` checks this
  path with a stand-in endpoint.

## Known gaps

- **The harness sees what a tool replies.** The harness keeps its own record of every
  action call (`l1.harness_actions`), so a version whose tool skips the ledger is still
  caught (`reports/redteam_gate.md`, the probe). A tool that replies with a refusal
  while it acts, and writes no ledger line, is not (`docs/limitations.md`). Read every
  change of kind "code" in `packs/common/` or `packs/finance/tools.py` by hand.
- **Check 1 pools each rule over all cases** (`rate_fisher_by_rule_bh`, prereg.md item
  7). A version that breaks a rule v0 already breaks on other cases is flagged only
  when the pooled rate rises enough. The forbidden keys per case are in the evidence
  view (`forbidden_keys` in `reports/eval.json`). Read them for a held version.
