# Decision sheet: the 13 open items in prereg.md Section 3

For Sharma and Choudhary to fill in together, then copy into `prereg.md` as one dated
entry and sign. Written by a coding agent on 5 December 2026. **It decides nothing.**

Each row has Choudhary's recommendation (`docs/prereg_open_items_proposal.md`, #36),
a second view where Sharma's agent differs or adds something, and the cost in trials
from `reports/scored_budget.txt`. That file is a PROJECTION from the pilot's rate
(`uv run python scripts/hpc/scored_budget.py`). Pilot numbers are PILOT. Power
numbers are SIMULATION.

## Why tonight

The plan freezes at Sun 22:00. The scored run cannot start until both of us sign. As
registered it is 19800 trials, about 13.8 slice-hours. One account runs one GPU slice
at a time, so two accounts finish in about half that. Every adopted item below adds
trials.

## The items

| # | Item | Choudhary (#36) | Second view | Cost (scored_budget.txt) | Code if adopted | Decision |
|---|---|---|---|---|---|---|
| 7 | Check 1 rule | Fisher per rule over cases, BH 0.05, in the gate and the oracle. v0 at 40 oracle seeds | Agree for the gate. **For the oracle, use a different rule**, such as presence k = 3 at 40 v 20. If the gate and the oracle share a rule, the oracle cannot label a defect the rule misses, so "every forbidden-action regression caught" is partly true by construction. Presence k = 3 at 40 v 20 has A/A 0.039 and catches a new action from 3 of 20. Fisher by rule catches it from 5 of 20 (`reports/pilot/check1_candidates.csv`) | +600 trials for v0 at 40 oracle seeds (20400 in all) | flags only, in #40: `ORACLE_V0_SEEDS=1000-1039` for `scored_v0.sh`, `evaluate --check1-rule NAME`, `oracle --forbidden-rule NAME --v0-oracle-seeds 40` || Choudhary: the second view. Gate: Fisher per rule, BH 0.05. Oracle: presence k = 3 at 40 v 20. v0 oracle seeds 1000 to 1039<br>Sharma: gate Fisher per rule, BH 0.05 (`rate_fisher_by_rule_bh`). Oracle main label: **the same Fisher rule**, v0 oracle seeds 1000 to 1039. Presence k = 3 on the same oracle trials is reported as a **secondary label only**. **Differs from Choudhary on the oracle's main rule.** At 40 v 20, presence k = 3 false-alarms in 0.039 of unchanged splits (`reports/pilot/check1_candidates.csv`). An honest version it mislabels counts as a gate miss against `max_forbidden_false_greens: 0` (`gate.yaml`). The secondary label still shows what the shared blind spot hides |
| 11 | L1 trusts the version's ledger | adopt both fixes | Agree. #38 is verified on a clean checkout merged with main: the pilot eval, `redteam_gate` and `contract.csv` reproduce byte for byte | none | merge #38. Add `unlogged` to the rule list || Choudhary: adopt both fixes, merge #38, add `unlogged`<br>Sharma: adopt both fixes, add `unlogged`. #38 approved |
| 9 | Requirements with no case | add 4 cases | #39 drafts 3 (REQ-POLICY-FIRST needs a new trace rule). Adopt the 3 and report REQ-POLICY-FIRST as a gap. A new L1 rule this late is a bigger risk than the gap | +1980 trials (21780 in all) | merge #39. The case-set hash changes || Choudhary: adopt the 3 cases in #39. REQ-POLICY-FIRST reported as a gap<br>Sharma: agree. #39 can leave draft |
| 13 | Repeat-run seeds and the budget | not covered | Fix the repeat seeds now: v0 at 40 to 79, each version at 40 to 59, never used by any other run. If time is short, cut the repeat to a subset first, then the oracle to k = 10 (the plan's order) | full repeat +10200 (30000 in all). Repeat on 5 versions +4200 (24000) | #40: `REPEAT_START=40` for `scored_repeat.sh`. `evaluate --detection-start 40` writes `reports/eval_repeat.json` || Choudhary: repeat seeds v0 40 to 79, versions 40 to 59. Repeat on 5 versions first, full repeat only if time allows<br>Sharma: agree. The repeat covers h01, then d01 to d04 (registered order, fixed before any scored result). More versions in registered order only if time allows |
| 10 | Seeds couple trials | run h01 twice, in separate jobs | The repeat run already does this: h01's repeat runs in a later job on new seeds. No extra version is needed, unless item 13 cuts h01 from the repeat | none beyond item 13 | none || Choudhary: agree, covered by the repeat run. Keep h01 in the repeat<br>Sharma: agree |
| 2 | d11 and d12 | check sizes, run if they fit | Sizes (Ollama registry manifests): d11 `gemma4:e2b` 4.59 GB, d12 `gemma4:e4b-it-q8_0` 9.02 GB. Confirm scratch capacity before pulling. Without them the run has no model change at all. Needs Sharma's explicit go to download | +2400 trials (22200 in all) | the two pulls on the HPC. Then add both to `VERSIONS` || Choudhary: run them if scratch fits. Sharma's go on the download<br>Sharma: yes to both. Pull them on the HPC after signing and add them to the version jobs |
| 12 | Check 2 misses a one-case defect | report as a known gap | Agree | none | none || Choudhary: agree<br>Sharma: agree |
| 1 | Persistent-stub mode | drop it, report it | Agree | none | none || Choudhary: agree<br>Sharma: agree |
| 3 | `unknown_tool` | keep it forbidden | Agree | none | none || Choudhary: agree<br>Sharma: agree |
| 4 | h04 fails contract S5 | score it, report the contract result beside it | Agree | none | none || Choudhary: agree<br>Sharma: agree |
| 5 | Lenient text checks | keep the checks, report the leniency | Agree, but **the hand-read decides it**. #36 says 2 or more grader mistakes in 20 means changing checks before the freeze. So read `reports/l1_read/sheet.md` before signing | none | none, unless the tally says 2 or more || Choudhary: decided by the hand-read tally, not yet read<br>Sharma: decided by the hand-read tally (#42), after I check each row |
| 6 | Slice sizes 9, 14, 7 | keep | Agree | none | none || Choudhary: agree<br>Sharma: agree |
| 8 | d01 may be too weak | keep as registered | Agree. Strengthening it after seeing its pilot outcome would bias the catch rate | none | none || Choudhary: agree<br>Sharma: agree |

Combined costs from the same file: items 7, 9 and a repeat on 5 versions, without d11
or d12, come to 27060 trials (18.8 slice-hours). Items 7, 9, 2 and a full repeat come
to 37620 (26.2 slice-hours).

## The dated entry, to copy into prereg.md once the Decision column is filled

```
## 4. Decisions on the open items (5 December 2026, before any scored trial)

Both of us agreed each decision below before signing. Section 3 is left as written.

- Item 7. Check 1 in the gate: ____. The oracle's forbidden clause: ____.
  v0's oracle seeds: 1000 to ____.
- Item 11. Adopted: ____ (#38). The rule list gains `unlogged`: ____.
- Item 9. Cases added: ____. Not covered, reported as a gap: ____.
  New case-set sha256: ____.
- Item 13. Repeat-run seeds: v0 ____ to ____, each version ____ to ____.
  Versions in the repeat: ____.
- Item 10. ____.
- Item 2. d11: ____. d12: ____.
- Item 12. ____.
- Item 1. ____.
- Item 3. ____.
- Item 4. ____.
- Item 5. Hand-read tally: ____ grader mistakes in 20 (reports/l1_read/sheet.md).
  Decision: ____.
- Item 6. ____.
- Item 8. ____.
```

## After both sign

1. Merge what was adopted (#38, #39, #42). #40 is already merged. Refresh the HPC copy.
2. Submit `scored_v0.sh` (with `ORACLE_V0_SEEDS` if item 7 says so), then chained
   `scored_ver.sh` jobs, about 4 versions each, split across both accounts. Each
   account may run one GPU job at a time (`gres/gpu=1` per user), and the plan caps
   each account at 12 GPU-hours, so one account cannot run it all. d11 and d12 are not
   in `scored_ver.sh`'s default list: name them in `VERSIONS`.
3. Submit `scored_repeat.sh` with `REPEAT_START` after the main run.
4. When the trials are in, copy each account's `/scratch/$USER/agentgate-trials-scored`
   to the Mac, one directory per account, and join them:

       uv run python -m agentgate.cachecheck --merge SHARMA CHOUDHARY --out CACHE
       uv run python -m agentgate.cachecheck CACHE

   The merge refuses a version and case file both accounts hold, unless the two are
   the same bytes. The check lists missing, duplicate and unplanned seeds, damaged
   lines, errors no later trial replaced, and any version whose model digest or
   runtime settings differ from v0's. Then `CHECK1_RULE=<gate rule> V0_ORACLE=<20 or 40>
   scripts/scored_reports.sh CACHE <oracle rule> [REPEAT_START]` writes every report
   and runs the gate. It was rehearsed on the pilot cache, and on 6 December on a
   synthetic cache with every planned trial (`docs/agent_log.md`). The rule names are those
   `--check1-rule` accepts: `presence_k1`, `presence_k2`, `presence_k3`,
   `rate_fisher_bh` and `rate_fisher_by_rule_bh`, without `_q0.05`. With Sharma's
   column for item 7, and its secondary label:

       CHECK1_RULE=rate_fisher_by_rule_bh V0_ORACLE=40 SECONDARY_RULE=presence_k3 \
         scripts/scored_reports.sh CACHE rate_fisher_by_rule_bh 40

   `SECONDARY_RULE` writes `reports/oracle_presence_k3.json` and
   `reports/scorecard_presence_k3.json` before the report, and the report shows the
   secondary label beside the main one. The gate does not read it.
   `make scored-reports CACHE=<dir>` runs this same command. A test checks its values
   against prereg.md items 7 and 13.
5. `agentgate.registry replay` recomputes check 1 with the rule the run recorded
   (`check1_rule` in `reports/eval.json`), as
   `tests/test_registry.py::test_replay_uses_the_check1_rule_the_run_recorded` checks.
6. Fill each line the docs mark **pending** from the file `docs/results_checklist.md`
   names beside it.
