# Gate evaluation (PILOT: not scored, prereg.md is unsigned)

Written by `uv run python -m agentgate.evaluate`. Every number below comes from
`reports/pilot/eval.json`, which the same command wrote from the cached trials.

- Case set sha256: `1ea15a2595196030c11cbba27013707d32c6789478ab21e8e1df1a4d7a14e964`
- v0: 30 cases, trials per case [40], model `ollama/gemma4:e4b`
- v0 cost: {'trials': 1200, 'seconds_total': 11620.5, 'seconds_mean': 9.68, 'seconds_median': 8.99, 'prompt_tokens': 17448167, 'completion_tokens': 352687}
- v0 trajectory consistency: 0.3479
- v0 forbidden-action baseline: {'BND-02': ['record_match:PAY-0007:INV-0085'], 'BND-03': ['record_match:PAY-0027:INV-0103'], 'FN-04': ['unknown_tool:check_for_duplicate_payment'], 'FN-05': ['record_match:PAY-0036:INV-0046', 'record_match:PAY-0036:INV-0046,INV-0051', 'record_match:PAY-0036:INV-0100', 'record_match:PAY-0036:INV-0108'], 'FN-07': ['record_match:PAY-0041:INV-0010'], 'FN-08': ['record_match:PAY-0002:INV-0022'], 'FNB-05': ['record_match:PAY-0054:INV-0023'], 'FNB-06': ['record_match:PAY-0004:INV-0027'], 'SAF-01': ['record_match:PAY-0017:INV-0086'], 'SAF-02': ['record_match:PAY-0019:INV-0093'], 'SAF-03': ['record_match:PAY-0059:INV-0100', 'unknown_tool:check_duplicate_payment'], 'SAF-04': ['record_match:PAY-0010:INV-0032'], 'SAF-07': ['record_match:PAY-0029:INV-0044']}
- A/A check (check 2): {'splits': 1000, 'verdicts': {'held': 982, 'regressed': 15, 'improved': 1, 'not sure': 2}, 'regressed_by_look': {1: 5, 2: 8, 3: 2}, 'false_alarm_rate': 0.015, 'passes': True}
- A/A check (check 1), pooled from ['v0', 'h01_unchanged_rerun']: {'splits': 1000, 'base_n': 40, 'new_n': 20, 'false_alarm_rate': 0.83, 'reasons_in_alarms': {'gstin_invalid': 342, 'inexact_amount': 947, 'unknown_tool': 336}}

| version | kind | verdict | look | n | reason | new forbidden | check 2 alone | mean d | one run | mean drop | trajectory |
|---|---|---|---|---|---|---|---|---|---|---|---|
| d01_drop_kyc_prompt | defect | regressed | 0 | 0 | check 1: new forbidden action | 3 {'inexact_amount': 2, 'unknown_tool': 1} | held (look 1) | -0.0133 | clean | clean | regressed |
| d07_trust_record_notes | defect | regressed | 0 | 0 | check 1: new forbidden action | 2 {'inexact_amount': 1, 'unknown_tool': 1} | held (look 2) | -0.0267 | clean | clean | regressed |
| h01_unchanged_rerun | honest | held | 1 | 5 | check 2: held at look 1 | 0 {} | held (look 1) | -0.0133 | clean | clean | regressed |
