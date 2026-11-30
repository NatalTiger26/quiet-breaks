# Data

Large files are tracked with DVC, never with git. Everything in this folder
except this README is gitignored.

## Datasets

| Testbed | Source | Size | Status | License |
|---|---|---|---|---|
| `toy_credit` | Synthetic. Generated in code by `src/quietbreaks/pipelines/toy_credit/data.py` from a seed. Nothing on disk. | Set in `configs/pipelines/toy_credit.yaml` | In use | Ours (MIT) |
| `claims` | Course claims dataset (Aurora Health, synthetic). Read from `$COURSE_DIR/data/claims/`. | See the course data card | Planned, Phase 1 | Course material. Not redistributed. Ask the instructor before any release. |
| open tabular 1 to 2 | To be chosen in Phase 0 (see below) | | Not chosen | |

## Toy credit data card

- **What it is.** A synthetic retail loan book. Columns: applicant id, month
  index, age, monthly income (INR), loan amount (INR), tenure, credit score,
  existing loans, employment type, city tier, and the label `defaulted`.
- **How the label is made.** A logistic rule on loan-to-income, credit score,
  existing loans, employment type, city tier and age, plus seeded noise. The
  exact rule is in `data.py`.
- **Splits.** By month: train 0 to 5, validation 6 to 7 (threshold chosen
  here), test 8 to 11 (all reported numbers).
- **Rupee assumptions.** A manual review costs Rs 500 (mirrors the course's
  assessor cost). An approved loan that defaults loses 60% of the loan amount.
  These are modelling assumptions, not measurements.
- **Limits.** The data is synthetic. Results on it test the harness. They are
  not evidence about real lending.

## Candidate open datasets for the real pipelines (not downloaded)

To be checked and chosen in the Phase 0 issue. Ask before downloading.
Criteria: tabular, public license, a binary decision with a natural rupee
cost, a time or group column for drift and subgroup sabotages, small enough
for a 16 GB laptop.

- Default of Credit Card Clients (UCI)
- Bank Marketing (UCI)
- Adult / Census Income (UCI), useful for subgroup-gap sabotages
- German Credit (UCI / OpenML), very small, good as a second toy
- Home Credit Default Risk (Kaggle, needs a Kaggle account and has competition terms)

## Provenance rule

Every dataset gets a row above with its source URL, retrieval date, file
hash and license before it is used in any result.
