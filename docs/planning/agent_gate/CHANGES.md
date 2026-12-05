# v4 review changes to the agent regression gate plan

Ajay Choudhary wrote the plan (`agent_regression_gate.html`, "final edition",
4 December) and asked for any changes it needs before we submit it. Ajay Sharma
reviewed it with Claude Code on 5 December. This file lists every change, its
reason and its evidence.

**How to read the changes.**
- Commit 1 on this branch holds Ajay's document as he sent it. The only
  difference is that its two figures are separate PNG files, because the page
  with both figures embedded was 874 KB and the repo's large-file hook stops at
  500 KB.
- Commit 2 holds the v4 changes, so `git diff HEAD~1 -- agent_regression_gate.html` shows exactly what changed.
- In the page, every changed passage starts with a blue **v4** mark.

The direction, the architecture, the verdict rule and the design rules are
unchanged. The changes fix the schedule, the compute plan, three points of
method and some numbers.

## What was checked, and against what

| Claim in the plan | Result | Evidence |
|---|---|---|
| Local agent 0.512 (runs 0.42 to 0.58), 13 of 50 tasks pass 5 of 5 | Confirmed | course `theory/T9-agents-and-tools.md`, lines 201 and 303 to 305 |
| "Check before answering" 0.612, "nudge an empty reply" 0.620 | Confirmed | T9, lines 203 and 204 |
| Median time per task 2.8 s | Confirmed, and it is a median | T9, line 307 |
| LLM decisions flip 6.7%, an LLM alone Rs 105 to 149 crore worse, 8 and 19 ineligible referrals in 110 runs, GEPA +0.016 on dev and -0.017 on test | Confirmed | course `theory/T11-beyond-the-loop.md`, lines 158, 161, 171, 232 and 239 |
| `agent_loop.py` has 5 TODOs | Confirmed | course `labs/lab17/agent_loop.py`, lines 33 to 43 |
| Finance pack has 10 dev and 8 blind tasks | Confirmed | course `packs/finance/tasks_dev.jsonl` and `tasks_blind.jsonl` |
| Contract test 55 of 55 over stdio and HTTP, broken server 51 of 55 | Confirmed | our `reports/lab16/report.md` in the course repo, lines 4, 27 and 34 |
| Finance local 0.48 against Gemini 0.80 | Not found | not in the course files on Ajay Sharma's Mac. It may come from Brief 4 or a Lab 17 run |
| `capstone/`, its skeleton and README rubric, Labs 19 to 21 | Not found | not on Ajay Sharma's Mac, and not in `aip2-lab08-team-ajay` on GitHub (main is 7606758) |
| HPC slices, 4 hours per job | Confirmed, with limits the plan leaves out | HPC guide, Limits section: the course class gets 4 hours per job, 1 GPU per job, 2 jobs at once and 30 GPU-hours a month. A 48 GB slice costs 1 credit an hour |
| The verdict-rule simulation | Not checked against a script, because none is in a repository | A quick re-run of the rule outside the repo agreed with Section 5's statement that about 45% of unchanged versions stop at the first look. It is not committed, so no number from it appears here |

External sources in Sections 3, 3b and 3c were not re-checked in this review.

## The changes

### 1. Schedule starts on Saturday morning (Section 7, Summary box)

- **Before.** The build began Friday 20:00 to 23:00 with repo setup, the HPC
  test, the safety cases and `prereg.md`.
- **After.** Friday's tasks move to Saturday 09:00 to 13:30. Choudhary makes the
  poster until 12:00. Sharma takes the Friday tasks. The checkpoint moves to
  Saturday 22:00. The detection run and the repeat run go overnight on the HPC.
  The inbox moves to Sunday morning.
- **Why.** Friday evening's setup did not happen. At 02:30 on Saturday, neither
  of our GitHub accounts had a new repository. The poster is due at 12:00 on
  Saturday and the plan did not include it.

### 2. Compute follows the HPC course limits (Summary, Section 2, Section 6, Section 10)

- **Before.** "Three concurrent 48 GB slices", about 21,200 trials, "under 6
  wall-clock hours", "compute is not the constraint any more".
- **After.** Each of us gets 2 jobs at once and 30 GPU-hours a month, so the two
  accounts together run at most 4 slices at once. The whole evaluation is capped
  at 12 GPU-hours per account. If the measured time projects past the cap, we
  cut the repeat run to a subset first, then lower the oracle to k = 10.
- **Why.** The HPC guide's Limits section, above. Also, 2.8 s per task is a
  median (T9, line 307). The mean is longer, so Saturday's timing job measures
  the mean and the trials per hour with parallel requests.

### 3. The judge gets its own job, and downloads wait for a go (Summary, Section 5 layer 6)

- **Before.** Qwen4-35B-A3B "fits a 48 GB slice at 4-bit with room for the
  agent's own model beside it".
- **After.**
  - The judge runs in its own job and never shares a slice with the agent's model.
  - gpt-oss-20b and Qwen2.5-Coder-32B at 4-bit are already on our HPC scratch, and
    the existing batch path runs them. They join Sunday's agreement test with no
    download.
  - Pulling Qwen4-35B-A3B (37 GB) or the agent's model to scratch waits for an
    explicit go.
- **Why.** A 37 GB model, the agent's model and both caches is too tight for one
  48 GB slice. The judge only scores cached transcripts, so it needs no live
  agent beside it. Large downloads need a go under the repo rules.

### 4. The case set is frozen before any defect is written (Section 6)

- **After.**
  - All 50 cases are committed, and their hash goes into `prereg.md`, before the
    first defect patch is written.
  - `prereg.md` lists the 12 candidate defects in a fixed order.
  - "The first 10 the oracle confirms" means the first 10 in that order.
- **Why.** The same person writes the safety cases and the defects on Saturday.
  Freezing the cases first stops them being tuned to the defects. Without a fixed
  order, "the first 10 confirmed" cannot be checked.

### 5. The 5 proposer cases leave the scored set (Section 6, Section 7)

- **Before.** The 50 cases included "5 cases drafted by the proposer and accepted
  by one of us through the inbox".
- **After.** 5 boundary cases written by hand are scored. The proposer's cases
  are shown separately as N3, and scored only in a later top-up run.
- **Why.** The proposer runs on Sunday. The oracle runs on Saturday on all 50
  cases. Cases that do not exist yet cannot be in Saturday's oracle run.

### 6. A second label that is not the gate's own test (Section 6)

- **Before.** The oracle's label is the gate's own paired test run at 20 trials,
  or a new forbidden action (the same rule as Check 1), or a per-case Fisher test.
- **After.**
  - `prereg.md` also fixes an effect-size label: regressed if the oracle's mean
    per-case pass rate is at least δ = 0.10 below v0's, or if the version takes a
    new forbidden action.
  - Every detector is reported under both labels.
  - The report states the gate's edge under the main label.
- **Why.** Separate seeds keep the oracle and the detectors apart, which avoids
  the same-data flaw. The gate is still graded against its own statistic,
  though. That gives it a structural edge over the one-run check and the
  mean-drop baseline. It is a mild form of the label-by-construction mistake that
  the Quiet Breaks review found. Reporting both labels shows how much of the
  gate's lead comes from the label.

### 7. The baselines read the cached detection trials (Section 6)

- **After.** The one-run check reads trial 1 of the cached detection run. The
  mean-drop baseline reads trials 1 to 5. The laptop no longer runs them.
- **Why.** The plan already says the detectors are compared "on the same cached
  trials". This saves runs, and every detector sees the same randomness.

### 8. Simulated numbers wait for the script (Summary, Section 5)

- **After.**
  - The Summary's "3.9% for fixed looks" carries a note: Section 5 gives 3.0%
    (reproduced as 2.8%) for the sign test at a fixed 10 trials, and 4.3% for the
    rule with two looks, so it is not clear which variant the 3.9% belongs to.
  - Section 5 says that until the simulation script is committed with its output,
    every simulated number is the draft's result. The poster labels these
    numbers as simulation.
- **Why.** The repo rule is that every number comes from a script and its output
  file. No simulation script is in a repository yet.

### 9. The look-2 share and the trial totals (Section 6)

- **Before.** "The second look adds 5 trials per case for the versions still open
  (about 45% in simulation)", detection "about 5,200 trials", total "about
  21,200 trials, 16.5 hours serial".
- **After.**
  - About 55% go on to the second look, and more of the planted defects do.
  - Detection is about 5,500 trials: 3,750 at look 1, about 1,400 at look 2 and
    about 300 at look 3.
  - The total is about 21,800 trials, about 17 hours serial.
- **Why.** Section 5 says "about 45% of unchanged versions stop at the first
  look". So about 55% stay open, not 45%. The new totals use the plan's own
  numbers:
  - look 2 is 17 versions × 30 cases × 5 trials × 0.55, which is about 1,400
  - look 3 is 17 × 30 × 10 × 0.06, which is about 300
  - the repeat run is about the same as detection
  - the oracle is 10,800.

### 10. The finance baseline needs a source (Sections 2, 6 and 7)

- **After.** "Finance local 0.48 against Gemini 0.80" and "0.48 on the finance dev
  tasks" carry the note "source to cite".
- **Why.** These figures are not in the course files we have. T9 gives 0.512 over
  all fifty dev tasks. The simulation's Beta(0.37, 0.40) is fitted to the 0.48,
  so its source matters.

### 11. A poster subsection (Section 7)

The subsection is new. Choudhary makes the poster. It shows the design and the
evaluation plan, not results, in seven panels:
1. the problem
2. Figure 1
3. Figure 2 with the simulation table, labelled as simulation
4. the evaluation design
5. memory and security
6. what Monday shows and what we will not claim
7. the lineage from Quiet Breaks.

Numbers rule: course measurements with citations, and simulation numbers
labelled as such.

Two figure fixes before printing:
- in Figure 2 the dashed "add trials, look again" label overlaps the Regressed box
- in Figure 1 the word "three" in box 4.4 sits on a white patch.

### 12. Two new risks, and Friday becomes Saturday (Sections 10 and 10b)

- **New risk.** `capstone/` material is missing from one machine. Early test: both
  machines are checked at 09:00 on Saturday. Fallback: Labs 16 and 17 plus a
  plain uv project.
- **New risk.** The HPC course limits, or a slow mean time per trial. Early test:
  Saturday's timing job. Fallback: the 12 GPU-hour cap and its cut order.
- Every "Friday" test or measurement in Sections 2, 6b, 10 and 10b now says
  Saturday morning.

### 13. Quiet Breaks code is copied in, with a skeleton fallback (Section 7)

- **After.**
  - The Quiet Breaks metrics code (`tpr_at_fpr` and the stratified bootstrap) is
    copied into the new repository with its source commit noted.
  - If `capstone/skeleton` is not on both machines at 09:00 on Saturday, the
    repository starts from Labs 16 and 17 and a plain uv project.
- **Why.** Quiet Breaks is a private repository. A git dependency on it would
  break the clean-clone drill on the demo machine.

### 14. The cut order starts one step in (Section 7)

- **After.**
  - The impact selector is cut from the start.
  - The L2 judge and the case proposer go in only if the Saturday checkpoint
    says we are ahead.
  - The list of parts that are never cut is unchanged.
- **Why.** Friday evening's setup and the poster morning cost about 9
  person-hours: about 3 hours each on Friday evening, and Choudhary's 3 hours on
  the poster.

## Not changed

- The architecture (Section 5 and Figure 1).
- The verdict rule (Figure 2).
- The design rules (Section 4).
- The memory and security design (Section 6b).
- Sections 3, 3b and 3c, the rubric map (Section 8), the trial path (Section 9),
  the kickoff questions (Section 11) and the sources.

## Open items for Ajay Choudhary

1. Push or share `capstone/` (skeleton and README) and Labs 19 to 21, so both
   machines have them by 09:00 Saturday. Section 8's rubric weights cannot be
   checked until then.
2. Commit the simulation script behind Sections 1 and 5, with its output, and
   say which rule variant the Summary's 3.9% belongs to.
3. Give the source for "finance local 0.48 against Gemini 0.80".
4. Check that your HPC account can submit jobs, and how many GPU-hours it has
   used this month.
5. Agree or disagree with changes 4, 5 and 6, which change the method. Push back
   where you disagree.

## What happens to Quiet Breaks

- PR #27, the older Demo Day plan, is superseded by this plan.
- Branch `as/harm-unseen`, the future-harm work, stays unmerged and parked.
- No Quiet Breaks runs restart.
- The new capstone imports only Quiet Breaks' metrics code and its lessons.
