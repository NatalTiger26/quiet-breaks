Retail loan approval. For each applicant the model gives p_default.

- If p_default is below the threshold, the loan is auto-approved. If it
  defaults, the lender loses 60% of the loan amount.
- Otherwise an underwriter reviews it at Rs 500 and decides correctly.
- The threshold is chosen to minimise rupee cost on validation months 6 to 7.
  Results are reported on test months 8 to 11. Training uses months 0 to 5.
- The serving API takes annual income. Features use monthly income, so serving
  must divide annual income by 12 before building features.
- Training and serving must compute features with the same function.
- Model: standardised logistic regression with a fixed seed.
