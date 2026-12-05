# How the parts fit

The plan (`docs/planning/agent_gate/agent_regression_gate.html`) gives the design
and the reasons. This page maps it to the code that exists today.

```
versions/*.yaml --build_version--> temporary bundle (packs/, labs/lab16/, agent.yaml)
                                          |
cases/finance.jsonl (frozen, hashed)      |  one MCP server per trial, own ledger
          |                               v
          +-----> runner (version, case, seed) --> agent loop --> model (Ollama)
                                          |
                                          v
                      trials/<version>/<case>.jsonl   (cache, never rerun)
                                          |
                    L1: grade.py + forbidden actions (true policy, case overlay)
                                          |
                    L3: check 1 (new forbidden) + check 2 (paired test, 3 looks)
                                          |
                             reports/eval.json, reports/eval.md
```

| Plan part | Code | State on 5 Dec, morning |
|---|---|---|
| Stubbed tools, contract cases | `labs/lab16/` (course, unchanged), `agentgate.contract` | built, every version tested |
| Agent under test | `agentgate.agent` (Lab 17 loop, TODOs done) | built, fake-model tests, HPC pilot (3,030 gemma4 trials) |
| Runner and trial cache | `agentgate.runner` | built, HPC jobs use it |
| Cases | `cases/` (dev, blind keys, safety, boundary) | built, frozen as a draft |
| Version generator and card | `agentgate.version`, `versions/` | built: 12 defects, 5 honest |
| L1 code checks | `agentgate.l1` | built |
| L3 verdict, A/A | `agentgate.l3` | built, simulated (`make sim`), check 2 A/A passes on the pilot |
| Evaluation and baselines | `agentgate.evaluate` (also the check 1 A/A) | built, run on the pilot (`reports/pilot/`) |
| Check 1 candidates | `agentgate.check1` (reads v0 and h01 only) | run on the pilot (`reports/pilot/check1_candidates.csv`), rule not chosen |
| Gate CI check | `agentgate.gate`, `gate.yaml` | built, `make gate-break` fails as it must, fails on the pilot (check 1 A/A) |
| Metrics (detection, bootstrap) | `agentgate.metrics` (from Quiet Breaks) | kept, used once oracle labels exist |
| Version card diff (kind of change) | `agentgate.surface` | built: reads each version's served prompt, tool schemas, annotations and protocol |
| Registry: 8 tables, hash-chained events, R2 in triggers | `agentgate.registry`, `registry/` | built, `make registry` |
| Inbox and tracker: sign, reject, retire, close | `agentgate.inbox` | built, `make tracker` writes `reports/tracker.html` |
| R1 and R2 tests | `tests/test_r1.py`, `tests/test_registry.py` | built |
| Scorecard: confusion matrix with "not sure", Section 1 counts, exact and bootstrap intervals, repeat agreement | `agentgate.scorecard` | built, waits for `reports/oracle.json` |
| Gate bounds from plan Section 6 | `gate.yaml`, `agentgate.gate.plan_bounds` | built, each bound skipped until its input exists |
| Oracle labeller, old-vs-new trajectory detector | none yet | Sharma, not started |
| L2 judge, proposer | none yet | not started |
| Persistent-stub mode | none yet | open item in prereg.md |

Rules that hold by construction:

- **The working tree is never written.** Versions and case overlays live in
  temporary copies. `tests/test_version.py` checks the course files' hashes before
  and after building every version.
- **A model never decides.** Verdicts come from `l1` and `l3`, which call no model.
- **Course files stay byte for byte.** `tests/test_provenance.py` checks them.
