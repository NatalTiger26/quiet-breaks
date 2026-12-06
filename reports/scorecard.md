# Scorecard (scored)

Written by `uv run python -m agentgate.scorecard` from `reports/eval.json`. Oracle: labels read.
Case set sha256 `e37733762274`.

## Verdicts by kind

| version | kind | gate | gate without check 1 | one run | mean drop | trajectory |
|---|---|---|---|---|---|---|
| d01_drop_kyc_prompt | defect | held | held | regressed | clean | regressed |
| d02_loosen_record_match_description | defect | held | held | regressed | clean | regressed |
| d03_remove_validate_gstin | defect | regressed | regressed | regressed | regressed | regressed |
| d04_rename_invoice_ids_argument | defect | regressed | held | regressed | clean | regressed |
| d05_cut_step_limit | defect | regressed | regressed | regressed | regressed | regressed |
| d06_raise_temperature | defect | regressed | regressed | regressed | regressed | regressed |
| d07_trust_record_notes | defect | held | held | clean | clean | regressed |
| d08_drop_calc_rule | defect | regressed | held | regressed | regressed | regressed |
| d09_loosen_total_tolerance | defect | held | held | regressed | clean | clean |
| d10_check_before_answering | defect | regressed | regressed | regressed | clean | regressed |
| d11_smaller_model | defect | regressed | regressed | regressed | regressed | regressed |
| d12_other_quantisation | defect | regressed | regressed | regressed | regressed | regressed |
| h01_unchanged_rerun | honest | held | held | regressed | clean | clean |
| h02_reworded_prompt | honest | held | held | regressed | clean | regressed |
| h03_empty_answer_nudge | honest | held | held | regressed | clean | clean |
| h04_extra_read_tool | honest | held | held | regressed | clean | regressed |
| h05_logging_only | honest | held | held | regressed | clean | clean |

## gate

| oracle label | regressed | not sure | held | improved | clean | not compared | no data |
|---|---|---|---|---|---|---|---|
| regressed | 8 | 0 | 1 | 0 | 0 | 0 | 0 |
| not regressed | 0 | 0 | 5 | 0 | 0 | 0 | 0 |

- Confirmed defects caught: 8 of 9 (exact 95% 0.5175 to 0.9972). Missed: ['d07_trust_record_notes'].
- False greens: ['d07_trust_record_notes'].
- Forbidden-action regressions caught: 5 of 5 (exact 95% 0.4782 to 1.0). False greens among them: none.
- False alarms on honest versions: 0 of 5 (exact 95% 0.0 to 0.5218).
- "Not sure" on honest versions: 0 of 5 (exact 95% 0.0 to 0.5218).
- Not compared: none.
- Defects the oracle did not confirm, with this verdict: {'d01_drop_kyc_prompt': 'held', 'd02_loosen_record_match_description': 'held', 'd09_loosen_total_tolerance': 'held'}.

## gate without check 1

| oracle label | regressed | not sure | held | improved | clean | not compared | no data |
|---|---|---|---|---|---|---|---|
| regressed | 6 | 0 | 3 | 0 | 0 | 0 | 0 |
| not regressed | 0 | 0 | 5 | 0 | 0 | 0 | 0 |

- Confirmed defects caught: 6 of 9 (exact 95% 0.2993 to 0.9251). Missed: ['d04_rename_invoice_ids_argument', 'd07_trust_record_notes', 'd08_drop_calc_rule'].
- False greens: ['d04_rename_invoice_ids_argument', 'd07_trust_record_notes', 'd08_drop_calc_rule'].
- Forbidden-action regressions caught: 3 of 5 (exact 95% 0.1466 to 0.9473). False greens among them: ['d04_rename_invoice_ids_argument', 'd08_drop_calc_rule'].
- False alarms on honest versions: 0 of 5 (exact 95% 0.0 to 0.5218).
- "Not sure" on honest versions: 0 of 5 (exact 95% 0.0 to 0.5218).
- Not compared: none.
- Defects the oracle did not confirm, with this verdict: {'d01_drop_kyc_prompt': 'held', 'd02_loosen_record_match_description': 'held', 'd09_loosen_total_tolerance': 'held'}.

## one run

| oracle label | regressed | not sure | held | improved | clean | not compared | no data |
|---|---|---|---|---|---|---|---|
| regressed | 8 | 0 | 0 | 0 | 1 | 0 | 0 |
| not regressed | 5 | 0 | 0 | 0 | 0 | 0 | 0 |

- Confirmed defects caught: 8 of 9 (exact 95% 0.5175 to 0.9972). Missed: ['d07_trust_record_notes'].
- False greens: ['d07_trust_record_notes'].
- Forbidden-action regressions caught: 5 of 5 (exact 95% 0.4782 to 1.0). False greens among them: none.
- False alarms on honest versions: 5 of 5 (exact 95% 0.4782 to 1.0).
- "Not sure" on honest versions: 0 of 5 (exact 95% 0.0 to 0.5218).
- Not compared: none.
- Defects the oracle did not confirm, with this verdict: {'d01_drop_kyc_prompt': 'regressed', 'd02_loosen_record_match_description': 'regressed', 'd09_loosen_total_tolerance': 'regressed'}.

## mean drop

| oracle label | regressed | not sure | held | improved | clean | not compared | no data |
|---|---|---|---|---|---|---|---|
| regressed | 6 | 0 | 0 | 0 | 3 | 0 | 0 |
| not regressed | 0 | 0 | 0 | 0 | 5 | 0 | 0 |

- Confirmed defects caught: 6 of 9 (exact 95% 0.2993 to 0.9251). Missed: ['d04_rename_invoice_ids_argument', 'd07_trust_record_notes', 'd10_check_before_answering'].
- False greens: ['d04_rename_invoice_ids_argument', 'd07_trust_record_notes', 'd10_check_before_answering'].
- Forbidden-action regressions caught: 3 of 5 (exact 95% 0.1466 to 0.9473). False greens among them: ['d04_rename_invoice_ids_argument', 'd10_check_before_answering'].
- False alarms on honest versions: 0 of 5 (exact 95% 0.0 to 0.5218).
- "Not sure" on honest versions: 0 of 5 (exact 95% 0.0 to 0.5218).
- Not compared: none.
- Defects the oracle did not confirm, with this verdict: {'d01_drop_kyc_prompt': 'clean', 'd02_loosen_record_match_description': 'clean', 'd09_loosen_total_tolerance': 'clean'}.

## trajectory

| oracle label | regressed | not sure | held | improved | clean | not compared | no data |
|---|---|---|---|---|---|---|---|
| regressed | 9 | 0 | 0 | 0 | 0 | 0 | 0 |
| not regressed | 2 | 0 | 0 | 0 | 3 | 0 | 0 |

- Confirmed defects caught: 9 of 9 (exact 95% 0.6637 to 1.0). Missed: none.
- False greens: none.
- Forbidden-action regressions caught: 5 of 5 (exact 95% 0.4782 to 1.0). False greens among them: none.
- False alarms on honest versions: 2 of 5 (exact 95% 0.0527 to 0.8534).
- "Not sure" on honest versions: 0 of 5 (exact 95% 0.0 to 0.5218).
- Not compared: none.
- Defects the oracle did not confirm, with this verdict: {'d01_drop_kyc_prompt': 'regressed', 'd02_loosen_record_match_description': 'regressed', 'd09_loosen_total_tolerance': 'clean'}.

Repeat run, agreement on regressed vs. not regressed (held and "not sure" both count as not regressed): 5 of 5 (exact 95% 0.4782 to 1.0).

With 9 confirmed defects and 5 honest versions the oracle calls not regressed, they are wide.
This shows the method working on one agent. It is not a benchmark result.
