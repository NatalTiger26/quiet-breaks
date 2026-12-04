# Data

Large files are tracked with DVC, never with git. Everything in this folder
except this README is gitignored.

## Datasets

| Testbed | Source | Size | Status | License |
|---|---|---|---|---|
| `toy_credit` | Synthetic. Generated in code by `src/quietbreaks/pipelines/toy_credit/data.py` from a seed. Nothing on disk. | Set in `configs/pipelines/toy_credit.yaml` | In use | Ours (MIT) |
| `claims` | Course claims dataset (Aurora Health, synthetic). Read in place from `$COURSE_DIR/data/claims/claims.parquet`. Months 0 to 13 only. | See the course data card | In use (Phase 0) | Course material. Not redistributed. Ask the instructor before any release. |
| `credit_default` | Default of Credit Card Clients (Yeh and Lien, UCI), OpenML id 42477 v1, parquet from https://openml.org/datasets/0004/42477/dataset_42477.pq, retrieved 2026-12-03 with `dvc import-url` to `data/credit_default/dataset_42477.pq` (only the `.dvc` pointer is committed). SHA-256 `07d788ff41012cdf03d6b9d7471aaf4d446431f3a0aa960f5ddcda97c9fa37c0`. | 30,000 rows, 23 features plus target `y`, 1.8 MB | Testbed working (`pipelines/credit_default`). Fetch with `uv run dvc update data/credit_default/dataset_42477.pq.dvc` | OpenML lists CC0. The UCI page lists CC BY 4.0. Cite Yeh and Lien (2009). Amounts are NT$. The rupee conversion in `configs/pipelines/credit_default.yaml` is an unchecked assumption. |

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

## Claims testbed notes

- **Splits.** Train months 0 to 9, validation 10 to 11 (threshold chosen
  here), test 12 to 13 (reported numbers and replayed traffic). Months 14 to
  23 are not used.
- **Features.** The 19 course Lab 8 features. `claims_in_last_90d` is
  recomputed point in time from the claim history. The column in the extract
  looks 90 days ahead and is never used.
- **Leak columns never used:** `assessor_note_length`, `approved_amount`,
  `diagnosis_text`.
- **Cost model.** Rs 500 per assessor review. A wrongly auto-approved claim
  costs its claim amount. From the course data card.
- **Course check.** `uv run python scripts/reproduce_course.py` runs the course
  protocol and writes `results/claims/course_reproduction.json` next to the
  course's reference numbers.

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
