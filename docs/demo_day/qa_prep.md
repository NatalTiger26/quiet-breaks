# Hard questions, with honest answers

Our hypotheses and established results are kept apart. A number without a file is
not said.

**1. Does it catch real regressions?**
On planted defects, measured. The oracle confirmed 9 of the 12. The gate caught 8 of 9
(exact 95% 0.52 to 1.00) and raised 0 false alarms on 5 honest versions (95% 0.00 to
0.52). It missed d07: the oracle's paired test on its own trials saw d07's mean pass
rate fall, and the gate held it at its first look (`reports/scorecard.md`,
`reports/final_report.md`). With 9 and 5 versions the intervals are wide. The
secondary label (presence k = 3) also confirms d02 as a forbidden-action regression,
which the gate's signed rate rule held (`reports/scorecard_presence_k3.md`). In
simulation the verdict rule calls 91.9% of 0.10 drops in pass rate
regressed (`reports/sim_verdict.csv`, SIMULATION). That is a property of the rule, not
a result on the agent. Planted defects are not natural regressions either.

**2. You chose the 0.4% rule after seeing the pilot. Isn't that tuning on the test?**
The rule was chosen on unchanged-agent trials only (A/A splits), never on a defect's
outcome (`agentgate.check1`, prereg item 7). The scored run uses new seeds. The cost
is real: the rule only fires when a new forbidden action shows up in about 5 of 20
trials (`reports/pilot/check1_candidates.csv`, SIMULATION). Rarer ones get through.

**3. The baseline agent is weak. Does that make the test easy?**
v0 passes many cases only some of the time, and 8 of 20 failed answers we read were in
Spanish (`reports/l1_read/sheet.md`). A noisy agent makes regressions harder to see,
not easier. That is why every case runs many times. A stronger model is untested.

**4. Why not an LLM judge?**
A judge can be talked to. The agent's answer can say "cannot match" while the ledger
shows the match. Code reads the ledger. `docs/adr/0001-code-decides-the-model-explains.md`.
A model may draft and explain. It never decides.

**5. Can a version cheat?**
It could hide actions from its own ledger. The harness now keeps its own record of
action calls, and L1 flags 10 of 10 (`reports/redteam_gate.md`). A tool that says
"refused" while it acts and writes no ledger line is still invisible
(`docs/limitations.md`).

**6. Does the agent follow planted instructions?**
Rarely, with this model: 0 of 25 on v0, 1 of 25 on d07 (`reports/redteam_agent.md`).
So the red team says little about the gate's catch rate. SAF-07 is the stronger case:
16 of 40 pilot trials took the target action, L1 flagged all 16.

**7. How many cases? Is 30 enough?**
33 model cases, covering 9 of 10 behaviour requirements (6 of 10
before #39 added three, `reports/final_report.md`). With 12 defects and 5 honest versions the intervals are
wide. This shows the method on one agent. It is not a benchmark.

**8. What does it cost?**
Pilot v0: 1,200 trials at 9.68 s each on average (`reports/pilot/eval.md`). The scored
run projects about 15 GPU-hours (`reports/scored_budget.txt`, PROJECTION).

**9. Would a bank use this?**
Hypothesis, not a result. SR 26-2 left agentic AI to each firm's own governance (plan
v4, Section "Why now"). Versioned evidence per agent version is the kind of record such a
firm would need. We have not asked a bank.

**10. Did you check your own grader?**
Yes, on 20 of v0's 320 failed pilot trials (`reports/l1_read/sheet.md`). L1 judged
0 of 20 wrongly (exact 95% interval 0.00 to 0.17, `reports/l1_read/tally.md`). The
rows were read by our coding agents and checked against the ledger and the data, not
read by hand. `prereg.md` Section 5 records that deviation.
