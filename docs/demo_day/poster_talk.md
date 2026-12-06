# Poster talk, 3 minutes

For Demo Day, Monday 7 December 2026. One of us talks, the other points. Every number
here comes from a file named beside it. Where a number is **pending**, say so.

| time | poster section | say |
|---|---|---|
| 0:00 | Header | We built a regression gate for AI agents. It reads agents and never changes them. When someone edits a prompt, a tool or a model, it tells the author whether the new version got worse, and shows the evidence. |
| 0:20 | 01, the problem | One run is an anecdote. In tau-bench, a frontier assistant passed about 61% of retail tasks once and about 25% on all 8 of 8 tries (Yao et al. 2024, their numbers). The error that hurts is the false green: a worse version that looks fine. |
| 0:45 | 02, the verdict | Old and new run the same cases, many times, against stubbed tools with a fresh ledger each time. Code decides: regressed, held, improved or not sure. Not sure goes to a person, never to a pass. |
| 1:10 | 03, the layers | Point at the release box. The author signs the release, not the gate. The registry is hash-chained, so a verdict can be recomputed from the event log. |
| 1:30 | 04, evidence | Pilot of 3,000 trials (`reports/pilot/eval.json`). The success test false-alarms 1.5% on an unchanged agent. Our first safety rule false-alarmed 83%. We caught that ourselves before the scored run. The proposed fix measures 0.4% on the same splits (`reports/pilot/check1_candidates.csv`). |
| 2:05 | 05, red team | Attacks on the gate's code: 10 of 10 blocked (`reports/redteam_gate.md`). We found three gaps and say them out loud. One is closed. |
| 2:30 | 05, what is pending | The scored run is in: 12 planted defects and 5 honest changes, every trial (`reports/scored_cachecheck.json`). The oracle confirmed 9 defects. The gate caught 8 of 9 and missed d07. It raised 0 of 5 false alarms on the honest versions and said "not sure" on 0 of 5. One run per case also caught 8 of 9, but alarmed on 5 of 5 honest versions. The intervals are wide (`reports/scorecard.json`, `reports/final_report.md`). The gate fails its own speed bound, and we left it red. We pre-registered the rules before seeing any of it. |
| 2:50 | Close | Ask what agent they would point it at. |

If they have 30 seconds, say rows 0:00, 0:45 and 2:30 only.
