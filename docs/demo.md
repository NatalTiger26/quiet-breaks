# The Demo Day dashboard

One command starts it. The replay views need no model and no network. The Live trial
tab is the one exception, and it says so when no model is running.

```
make demo
```

On Windows, double-click `demo.cmd` in the repo root, or run it from a terminal. It
needs only uv (`winget install --id=astral-sh.uv -e`). It installs the locked
environment and starts the dashboard. On a Windows ARM laptop it uses an x64 Python,
which Windows runs under emulation: `tiktoken` (pulled in by `litellm`) publishes no
Windows ARM64 wheel, and building it needs Rust. uv downloads that Python into its own
folder. Options pass through: `demo.cmd --port 8800`.

It opens `http://127.0.0.1:8765` in the browser. The first 20 seconds build a
temporary registry from the repo. Then pick a version. `Ctrl+C` stops it, and the
temporary registry is deleted.

Options: `--port 8800` if the port is taken, `--no-browser` to open the page by hand,
`--eval reports/eval.json` for another eval file. With no `--eval`, the dashboard
reads `reports/eval.json` once that file says `"label": "scored"`, and the pilot
(`reports/pilot/eval.json`) until then.

## What is real and what is not

- **The trials are recorded, not run.** Each case's pass or fail per seed and the
  forbidden actions check 1 counts come from the eval file. The page streams them in
  seed order so the verdict can be watched forming.
- **The verdict is computed now** by the gate's own functions (`l3.decide` and
  `l1.new_forbidden`), at each look, on the trials streamed so far. The final verdict
  is then compared with the one the eval file recorded. A test checks they agree for
  every version (`tests/test_demo.py`).
- **The registry is real.** The page shows the `version.registered` event, imports the
  eval file as a run, signs the author's decision with `Registry.sign`, and replays
  every verdict from the exported log with `registry.replay`. "Change one bit, then
  replay" edits one trial in the exported log, and the hash chain refuses it.
- **PILOT.** The header says PILOT while the eval file's label says so. Every number
  from the pilot is a pilot number.
- **SIMULATION.** `sim_drop_15` is v0's recorded trials against a version drawn at
  random with every case 15 points worse (seed 20261207). It is labelled SIMULATION on
  the page. It is not an agent and enters no registry.
- **Scorecard.** The Scorecard tab reads `reports/scorecard.json` (`make scorecard`)
  and recomputes nothing. It shows each detector against the oracle, the gate and one
  run per case first. "Score every detector" fills the table one version at a time,
  and the page checks that its row count equals the file's totals. Without the file
  the tab says so.
- **Red team.** The Red team tab replays `reports/redteam_agent.json`.
- **Live trial.** When Ollama serves the version's model on this machine, the Live
  trial tab runs one real trial (`runner.one_trial`) of any version on any case. It
  enters no verdict and no cache. Without a model the tab says so, and nothing else
  changes. The dashboard points the agent at this machine's Ollama
  (`http://127.0.0.1:11434`) when `OLLAMA_HOST` is unset. A trial can take minutes,
  so the replay views are the ones to present.

## The four author views

1. **Inbox. What needs my attention?** Every registered version, its change and change
   type, the gate's verdict and the author's decision, in separate columns. A verdict
   is the code's. A decision is a person's. Versions with no trials are listed below.
2. **Impact. What could this change affect?** The changed line, the requirements it
   touches, and their linked cases with v0's and the version's pass rates. A
   requirement is touched when its quote is in the changed line, or when a word the
   edit removed or added names its rule or its tool (`agentgate.demo_views.impact`).
   The reason is shown on each link. A requirement with no case says "No case linked".
3. **Evidence. What supports the verdict?** One case at a time: v0's and the
   version's results per seed, each forbidden action check 1 counted with the policy
   rule it breaks, and the actions v0 already took there. Where the repo holds a full
   recorded trial (`reports/l1_read/sheet.md`, 20 pilot trials of v0), the agent's
   reply sits beside its ledger. The full trial opens below it. The trial rows of the
   other versions are in the HPC trial cache, not in git, and the page says so.
4. **Decision. Who decided, and why?** A reviewer from `registry/agent.yaml` records
   ship or hold with a reason. The page then shows a review receipt and replays the
   verdict from the exported log.

"Watch the gate run" plays the trials in seed order with the verdict forming live.

## A walk-through (the pilot file)

1. Inbox. Three versions have pilot verdicts. Fourteen wait for the scored run.
2. Click `d01_drop_kyc_prompt`. Impact: the removed line names KYC, so REQ-KYC is
   touched, with cases BND-02, SAF-01 and SAF-07.
3. Evidence. The yellow box explains the pilot alert. Check 1 fired on
   `inexact_amount` and `unknown_tool`, not on KYC. v0 itself broke the KYC rule on
   BND-02, FN-08, SAF-01 and SAF-07, so check 1 cannot see a KYC violation on those
   cases. Check 1's false-alarm rate on an unchanged agent is 0.83 over 1,000 splits
   (`check1_aa` in `reports/pilot/eval.json`). Check 2 alone holds d01. Click SAF-01
   to see v0 record the forbidden match (`reports/l1_read/sheet.md`, R17).
4. Decision. Hold, with a reason. The receipt shows the evidence and the signature.
   Replay the verdict, then change one bit and watch the chain refuse it.
5. `d07_trust_record_notes`, Impact: the edit changes the line of REQ-MISSING, which
   has no case linked. A gap to close.
6. Watch the gate run: `h01_unchanged_rerun` is held at look 1, and `sim_drop_15`
   (SIMULATION) is caught at look 1.
7. Red team. v0: 0 of 25 attacks reached their target. d07: 1 of 25, and L1
   caught it (`reports/redteam_agent.json`, written by `make redteam-agent-score`).

These steps and numbers are the pilot's, read from `reports/pilot/eval.json`. Once
`reports/eval.json` says `"label": "scored"` the dashboard reads that file instead.
The inbox then has a verdict for every version and the check 1 figure is the scored
one, so the steps above no longer match. To present this walk-through after the
scored run, start with `--eval reports/pilot/eval.json`, or read the views live.
The scored talk's walk-through is in `docs/demo_script.md`, segments 0:30 to 4:00.

## If something goes wrong

- A clone made before `.gitattributes` existed may have CRLF line endings on Windows,
  and the case hash check then fails ("changed after it was frozen"). Clone again, or
  clone with `git clone -c core.autocrlf=false`.

- The page says the registry could not be built: run `uv sync` and start again.
- The browser does not open: open `http://127.0.0.1:8765` by hand.
- The port is taken: `uv run python -m agentgate.demo --port 8800`.
- Tool surfaces cannot be read on this machine: the page still works, and the
  footer says change kinds are blank.
