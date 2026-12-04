Health insurance claims triage for Aurora Health. For each new claim the model
gives p_reject, the probability the claim should be rejected.

- If p_reject is below the threshold, the claim is auto-approved and paid. If
  it should have been rejected, Aurora loses the claim amount.
- Otherwise an assessor reviews it at Rs 500 and decides correctly.
- The threshold is chosen to minimise total rupee cost on the validation
  months (10 to 11). Results are reported on test months 12 to 13. Training
  uses months 0 to 9. Rows are sorted by claim_id for reproducibility.
- Features must be known when the claim arrives. claims_in_last_90d counts only
  earlier claims on the same policy in the 90 days before. The raw extract's
  claims_in_last_90d, assessor_note_length and approved_amount must never be
  used.
- Training and serving must compute features with the same function.
- The serving API must accept every valid claim (domain limits, not sample
  limits) and use exactly the evaluated threshold.
- Model: HistGradientBoostingClassifier, seed 42.
