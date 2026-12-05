# The Demo Day dashboard

One command starts it. It needs no model and no network.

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
- **Red team.** The Red team tab replays `reports/redteam_agent.json`.
- **Live trial.** When Ollama serves the version's model on this machine, the Live
  trial tab runs one real trial (`runner.one_trial`) of any version on any case. It
  enters no verdict and no cache. Without a model the tab says so, and nothing else
  changes.

## A two-minute walk-through

1. `h01_unchanged_rerun`. Nothing changed. Check 2 calls it held at look 1, after 5
   trials per case (`reports/pilot/eval.json`). The recomputed verdict equals the recorded one.
2. `sim_drop_15`. A real 15-point drop, simulated. Check 2 calls it regressed at
   look 1. The one-run and mean-drop baselines agree here.
3. `d01_drop_kyc_prompt`. The page says regressed, from check 1, and then says why to
   read it with care. On the pilot, check 1 raised a false alarm on 830 of 1,000
   splits of an unchanged agent (`check1_aa` in `reports/pilot/eval.json`, written by
   `make eval`). So this alarm is not yet evidence that the gate saw
   the KYC defect. Check 2 alone holds d01. Fixing check 1 is prereg item 7.
4. Sign a decision. Shipping a regressed version without a note is refused. A name
   not in `registry/agent.yaml` is refused.
5. Replay the log, then change one bit and replay. The chain refuses the edited log.
6. Red team tab. v0: 0 of 25 attacks reached their target. d07: 1 of 25, and L1
   caught it (`reports/redteam_agent.json`, written by `make redteam-agent-score`).

## If something goes wrong

- A clone made before `.gitattributes` existed may have CRLF line endings on Windows,
  and the case hash check then fails ("changed after it was frozen"). Clone again, or
  clone with `git clone -c core.autocrlf=false`.

- The page says the registry could not be built: run `uv sync` and start again.
- The browser does not open: open `http://127.0.0.1:8765` by hand.
- The port is taken: `uv run python -m agentgate.demo --port 8800`.
- Tool surfaces cannot be read on this machine: the page still works, and the
  footer says change kinds are blank.
