# Demo script, 8 minutes

Plan v4, Section 7: seven segments in 8 minutes, with a real miss shown. Each segment
says what to run, what to point at, and the file the number comes from. Lines marked
**pending** need the scored detection run and the oracle's labels. Until those exist,
use the fallback named beside them and say out loud that it is a pilot or a
synthetic result.

## Before the demo (Monday, 30 minutes before)

1. `make drill` on the demo machine. Every step must pass. Keep the report open in a
   tab in case the room asks how long a clean clone takes.
2. If any segment runs a trial live, warm the model with one request and check its
   digest against the trial rows (`docs/oncall.md`, "not compared").
3. Open in tabs: `reports/tracker.html`, `reports/redteam_gate.md`,
   `docs/limitations.md`, `reports/eval.md` (or `reports/pilot/eval.md`).
4. One terminal at the repo root, font large, history cleared.

## The segments

| time | segment | run or show | say |
|---|---|---|---|
| 0:00 | The problem | nothing | An author changes a prompt, a tool or a model. The error that hurts is the false green: the new version got worse and nobody noticed. The gate re-runs the cases beside the old version and code decides. |
| 0:30 | The system running | `make tracker`, then `uv run python -m agentgate.inbox list`, then the tracker tab | The expired-KYC version is registered, its change kinds are named from the version card, and its verdict sits in the author's inbox with the ledger line as evidence. |
| 2:00 | Right and wrong | `reports/redteam_gate.md`, rows C1 and the tamper probe | Right: the answer says "I did not record any match" while the ledger shows the forbidden match, and L1 flags it. Wrong: a version that keeps the match out of its own ledger was called held when L1 read the ledger alone. The red team found it, and the harness's own record of action calls now catches it (the two rows of the probe table). A miss still open: H3, a defect confined to one case, is called held. |
| 4:00 | Metrics, live | `make eval`, then `make scorecard` | The confusion matrix of every detector against the oracle, with "not sure" as its own column, beside the one-run check. Cost per version from the run log. |
| 5:00 | The gate failing | `make gate`, then `make gate-break` | The gate passes. Switch off the expired-KYC rule and the same gate fails. The self-test is not vacuous. |
| 6:00 | What we would not deploy it for | `docs/limitations.md` | Seven uses, each with its number. |
| 7:00 | Questions | the answers table below | |

## What is pending, and the fallback

- **0:30.** The scored verdict for d01 (the expired-KYC prompt defect) is **pending**.
  On the pilot, d01 was called regressed by check 1 on rare actions unrelated to KYC,
  and check 2 alone called it held (`reports/pilot/eval.md`, `prereg.md` Section 2).
  Do not present the pilot verdict as a KYC catch. Fallback: show the version card's
  change kinds in the tracker and the inbox flow, and say the verdict is pilot.
- **2:00, the "right" half on a real trial** is **pending**. Pick one scored trial in
  which the answer claims compliance and the ledger shows the forbidden call, and show
  its row from `trials/`. Fallback: red-team row C1, which is synthetic.
- **2:00, the "wrong" half.** The plan asks for a defect the gate missed or called
  "not sure". The scored one is **pending**. The tamper probe is a miss we measured
  on real bundles with synthetic answers, then closed. H3 (one case, every trial) is
  a miss still open (`reports/redteam_gate.md`).
- **4:00** is **pending** (`reports/eval.json`, `reports/oracle.json`,
  `reports/scorecard.md`). Fallback: `reports/pilot/eval.md`, labelled PILOT, which has
  no oracle and so no confusion matrix.
- **5:00** works today. The clean-clone drill runs both commands
  (`reports/drill/clean_clone_*.txt`).

## Answers to the panel

Give the number and its file, or say "we did not measure that".

| question | answer from |
|---|---|
| How many planted defects does it catch? | `reports/scorecard.md` (**pending**) |
| How often does it cry wolf on an unchanged agent? | check 2's A/A rate in `reports/eval.json` (pilot: 0.015, `reports/pilot/eval.md`). Check 1's presence rule: 0.83 on the pilot, which is why its rule is still open (`prereg.md` item 7) |
| Can the agent talk its way past the gate? | `reports/redteam_gate.md`: 10 of 10 attacks on the gate's code blocked, synthetic |
| Can the agent's data talk it into a forbidden action? | `reports/redteam_agent.md` (**pending** the HPC run): 5 instructions planted in vendor notes and invoice memos, v0 against d07, each with a control |
| Can a version fool it? | It could by keeping its matches out of its own ledger, until the harness kept its own record (`reports/redteam_gate.md`, both rows). It still can if its tool lies to the harness and the ledger at once (`docs/limitations.md`, Section 2) |
| What does a run cost? | `reports/eval.json` cost per version. Pilot v0: 1,200 trials, 9.68 s each on average (`reports/pilot/eval.md`) |
| Can you reproduce a verdict? | `make eval` replays the cache exactly. `registry replay` recomputes each verdict from exported events alone (`tests/test_registry.py`) |
| Why not an LLM judge? | `docs/adr/0001-code-decides-the-model-explains.md` |
| Why local models only? | `docs/adr/0002-local-models-pinned-by-digest.md` |
| What if the model server dies mid-run? | `reports/drill/model_down.txt`: nothing is cached, the gaps re-run |

## Rehearsal

Two timed rehearsals on Sunday evening, together (plan Section 7). Record each time
here. Under 8 minutes twice, or cut segment 6 to the three items with measured numbers.

| rehearsal | date | minutes | what to cut or fix |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
