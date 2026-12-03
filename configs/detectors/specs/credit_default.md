Credit card default monitoring (open data, Taiwan 2005). For each account the
model gives p_default, the probability the client defaults next month.

- If p_default is below the threshold, nothing happens. If the client
  defaults, the issuer loses 60% of the positive September bill.
- Otherwise the credit line is frozen pending review. That costs Rs 500 for
  the review, plus 5% of the credit limit as lost margin when the client would
  not have defaulted.
- The threshold is chosen to minimise rupee cost on the validation share.
  Results are reported on the test share. The split is a seeded random
  60/20/20 split, stratified by the label, because the data has no time order.
- Amounts are NT$, converted to rupees with a fixed rate from the config.
- Training and serving must compute features with the same function.
- The serving API must accept every valid account (domain limits, not sample
  limits) and use exactly the evaluated threshold.
- Model: HistGradientBoostingClassifier, seed 0.
