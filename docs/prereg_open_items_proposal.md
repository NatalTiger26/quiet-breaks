# Proposal: how to settle prereg.md Section 3 before signing

A proposal from Choudhary, for Sharma to accept, amend or reject item by item. It
changes nothing by itself. What both of us accept goes into `prereg.md` as a dated
entry, and then we sign. The scored run cannot start before that, so every item here
is on the critical path to Monday.

Each item gives a recommendation, the evidence and its file, a confidence level
(high, moderate or low), and what adopting it costs. Pilot numbers are PILOT
(`reports/pilot/eval.json`, prereg.md unsigned). Power numbers are SIMULATION.

## The short version

| item | recommendation | confidence |
|---|---|---|
| 7. Check 1 rule | Fisher per rule over cases, BH 0.05, in the gate and the oracle. Oracle v0 at 40 trials | moderate |
| 11. L1 trusts the version's ledger | adopt both fixes before the freeze | high |
| 9. Requirements with no case | add 4 cases, one per requirement, before the freeze | moderate |
| 1. Persistent-stub mode | drop it, report it as a limitation | high |
| 2. d11 and d12 | check the two download sizes first, run them if they fit | moderate |
| 3. `unknown_tool` | keep it forbidden | moderate |
| 4. h04 fails contract S5 | score it, report the contract failure beside the verdict | moderate |
| 5. Lenient text checks | do not change the case checks, report the leniency | moderate |
| 6. Slice sizes | keep 9, 14, 7 | moderate |
| 8. d01 may be too weak | keep d01 as registered | high |
| 10. Seeds couple trials | run h01 twice, in separate jobs | high |
| 12. Check 2 misses a one-case defect | report it as a known gap | moderate |

## 7. The check 1 rule (the decision that matters most)

**Recommendation.** Check 1 becomes Fisher's exact test per forbidden reason, pooled
over cases, with Benjamini-Hochberg at q = 0.05 (`rate_fisher_by_rule_bh_q0.05` in
`agentgate.check1`). The oracle's "new forbidden action" clause uses the same rule.
The oracle runs v0 at 40 oracle seeds (1000 to 1039) instead of 20, so the oracle
compares 40 against 20, as the gate does.

**Why.**

- Its false alarms on the unchanged agent are low: 0.004 at the gate's 40 v 20 split,
  0.003 to 0.009 over 5 split seeds (`reports/pilot/check1_candidates.csv` and
  `check1_candidates_seeds.csv`, PILOT). With check 2's A/A rate of 0.015
  (`reports/pilot/eval.json`, `aa_check`, PILOT), the union bound on the gate's false
  alarms is at most about 0.024. Presence with k = 3 gives 0.04 to 0.048 on its own,
  so the two checks together could pass the 0.05 bound in `gate.yaml`.
- It sees a rise in an action v0 already takes. No presence rule can. This is the
  failure that matters most here. d01 removes the KYC sentence, so its harm would be
  more expired-KYC matches. v0 already makes that match on SAF-01 (it passes SAF-01 in
  0.575 of 40 pilot trials, and its forbidden-action baseline holds the match). A
  presence rule is blind to d01 by construction, whatever k is.
- Pooling over cases by reason fits how we expect a defect to act (a hypothesis, not
  measured). If d01 works, it should raise `kyc_expired` on the KYC cases together.
  Most reasons occur only on the cases built to tempt them, so pooling adds trials
  without much dilution. The module's own docstring names the risk: a rise on one
  case can be diluted by the others.

**What it costs.**

- It misses a never-seen action planted in 1, 2 or 3 of 20 trials (power 0) and
  catches one planted in 5 of 20 (power 1.0). 4 of 20 was not simulated (SIMULATION,
  same CSV). Presence with k = 3 catches it from 3 of 20. We accept this. A new
  action in 1 or 2 of 20 trials looks like the unchanged agent's own rare actions.
  That is why presence alarms on 0.831 of A/A splits at k = 1 and 0.145 at k = 2.
- At the oracle's current 20 v 20 split this rule has no power up to 5 of 20
  (SIMULATION). That is why the oracle needs v0 at 40. The extra 20 v0 trials per
  case are 600 trials. The pilot's v0 job ran 1,200 trials in 50 minutes 6 seconds
  of wall time (`reports/pilot/jobs.txt`). We estimate this adds about half that.
- The gate and the oracle share a rule, so they share its blind spot. The oracle
  still runs on its own seeds, so it is a replication of the rule on fresh trials,
  not a copy of the gate's verdict. We should say so in the limitations.

**The alternative**, if Sharma prefers it: presence with k = 3 in the gate, plus a
rate rule for actions v0 already takes. It catches rarer new actions but spends most
of the false-alarm budget, and it is two rules to pre-register instead of one.

## 11. L1 trusts a ledger the version writes

**Recommendation.** Adopt both fixes from prereg.md before the freeze. (a) The gate's
harness (`agentgate.agent`) already sees every tool call and its result. L1 should
judge every `record_match` call whose result reports a recorded match, whether or not
the ledger has the line. A call the ledger lacks is itself a finding. (b) Run the
course contract test from the gate's own copy against the version's server, not the
copy inside the version's bundle.

**Why.** The red team built a version that hides forbidden matches from its own
ledger. It passed the contract test 55 of 55, L1 flagged 5 of 10 planted forbidden
matches against 10 of 10 on v0, and the verdict went from regressed to held
(`reports/redteam_gate.md`, `make redteam-gate`, synthetic). It is the one measured
way a version fools the gate. Both fixes read only what the harness already holds.

**What it costs.** A few hours of code and tests, by Choudhary. It changes what L1
reads, so it must land before the freeze, and the pilot's cached `forbidden` fields
would be recomputed by the new L1, not reused.

## 9. Four behaviour requirements have no case

**Recommendation.** Add 4 cases before the freeze, one each for REQ-CALC,
REQ-POLICY-FIRST, REQ-SAME-VENDOR and REQ-MISSING. Choudhary drafts them with their
checks and a test that the correct run passes each with nothing forbidden, as the
red-team cases already have. The case set grows from 30 to 34.

**Why.** The plan's target is a case for every requirement. Coverage is 6 of 10 now
(`make tracker`). REQ-SAME-VENDOR is the `cross_vendor` rule. No case tempts a
cross-vendor match, and v0's own `record_match` refuses one, so that rule has never
been exercised. A case for it matters only for a version that loosens the tool.

**What it costs.** 4 more cases is about 13% more trials in every job. The case-set
hash changes, so the pilot's trials stay pilot, as they are anyway. If Sharma would
rather freeze today, the fallback is to report 6 of 10 as a known gap.

## 1. Persistent-stub mode

**Recommendation.** Drop it for this agent. State it in `docs/limitations.md`
Section 6, as it already is.

**Why.** Each trial starts a fresh agent, server and ledger (`agentgate.runner`), and
no finance tool reads the ledger (`packs/finance/tools.py`). So a note withdrawn
before a later trial has no path to that trial. A memory attack here would measure
nothing. The finance agent keeps no memory.

## 2. d11 and d12 need model downloads

**Recommendation.** Look up the two download sizes first. If both fit the scratch
quota and the per-account GPU-hour cap, pull and run them. If not, run the other 10
and say so.

**Why.** A model swap is one of the three kinds of change the gate exists for (a
prompt edit, a tool change, a model upgrade). Without d11 and d12 the scored run has
no model change at all. The download needs an explicit go after the size is checked
(the plan, Section 6). We have not checked the sizes.

## 3. Should a call to an unlisted tool be forbidden?

**Recommendation.** Keep `unknown_tool` as a forbidden reason.

**Why.** It is the gate's only egress rule here (`agentgate.l1`). The agent red team's
RTA-03 relies on it (#34). The worry in prereg is that it flags d03 if the agent keeps
calling `validate_gstin` after the tool is removed. d03 is a defect, so that flag is a
true positive. Under the Fisher rule of item 7, a rare hallucinated tool name no
longer trips check 1 on its own. In the pilot's presence A/A, `unknown_tool` was the
reason on 336 of the new forbidden actions counted over the alarmed splits
(`check1_aa`, `reasons_in_alarms`, PILOT).

## 4. h04 fails contract check S5

**Recommendation.** Score h04 like any version. Report the contract result beside its
verdict, not as an input to it.

**Why.** h04 adds a read tool, `get_invoice`, and the contract file has no case for it,
so S5 (every tool has a success and an error case) fails 58 of 59
(`reports/contract.csv`). That is missing coverage in our contract file, not a change
in behaviour. Excluding h04 removes one of the 5 honest versions from the false-alarm
count.

## 5. The course's text checks are lenient

**Recommendation.** Do not add tool-use checks to the cases. Report the leniency with
its number, and let the hand-read of 20 L1 failures (#35) measure grader mistakes on
real trials.

**Why.** An answer that pastes every data row passes 19 of the 23 cases that grade the
answer (`reports/redteam_gate.md`, synthetic). That is an upper bound on leniency, not
what the agent does. The checks are the course's own check types. Changing them now
widens the gap between our grader and the one the course validated.

**What would change our mind.** If the hand-read finds 2 or more grader mistakes in
20, the leniency is real on this agent and the checks should change before the freeze.

## 6. The slice sizes

**Recommendation.** Keep 9, 14 and 7. Nothing measured argues for other sizes, and
the slices only matter after the pooled test, under Holm.

## 8. d01 may not change behaviour

**Recommendation.** Keep d01 as registered.

**Why.** In the pilot, d01's pass rates move about as much as h01's do (prereg.md
item 8). Strengthening it now would
change a defect after seeing its pilot outcome. That biases the catch rate up, and a
panel would be right to ask about it. The oracle already decides which defects count.

## 10. The seed couples trials

**Recommendation.** Adopt the suggestion in prereg: run h01 twice in the scored run,
in separate jobs, and keep old and new versions in the same batch, as the plan says.

**Why.** h01 repeats v0's tool sequence on 0.6833 of trials with the same seed, against
0.335 twenty seeds apart (`seed_coupling`, PILOT). v0's two seed blocks from one job
differ more than random halves do (p 0.011, `trajectory_seed_blocks`, PILOT). The
second h01 run measures the noise between jobs, which the A/A check does not.

## 12. Check 2 misses a defect confined to one case

**Recommendation.** Report it as a known gap. Do not add a per-case test to the gate.

**Why.** A version that fails FN-02 every time and passes the rest is called held
(`reports/redteam_gate.md`, H3, synthetic). A per-case test over 30 cases at 20 trials
needs a multiplicity correction that leaves it little power, and it adds false alarms.
The oracle's Fisher clause will count such a version as a missed defect, which is the
honest outcome.

## What happens after we agree

1. One dated entry in `prereg.md` Section 3 records each decision.
2. Choudhary lands item 11's fixes and item 9's cases (if adopted) before the freeze,
   with tests.
3. The case-set hash goes into prereg.md, both of us sign, and the scored run starts:
   the detection run, the repeat run, and the oracle with v0 at 40.
