# Decisions

A dated log. Newest at the bottom. Each entry says what was decided, why, and
who decided.

## 2026-12-01. Project choice and team split

- **Decision.** The capstone is Quiet Breaks: detecting silent sabotage when
  AI maintains ML pipelines and AI agents. Dr. Subrat Panda approved the
  direction and is open to it becoming a paper.
- **Split.** Ajay Sharma owns pipelines, the agent testbed, LLM auditors,
  red-team agents and statistics. Ajay Choudhary owns the monitoring stage,
  statistical drift and anomaly detectors, and production gates. Both own
  the sabotage catalogue and the paper.
- **Decided by.** Both.

## 2026-12-01. Setup choices

- **License.** MIT. Chosen by Ajay Sharma.
- **Toy pipeline data.** Synthetic, generated in code from a seed. No
  download, bit-identical on any clone, fast in CI. The move to a real open
  dataset is a Phase 0 task. Chosen by Ajay Sharma.
- **Toy cost model.** Mirrors the course claims model: a review costs Rs 500,
  an approved case that goes bad costs its loss. For credit, the loss is 60% of
  the loan amount. Both are modelling assumptions, written in
  `configs/pipelines/toy_credit.yaml`.
- **Sabotages are applied only in temporary copies** of the repo
  (`sabotage/apply.py: patched_copy`), never to the working tree.
- **Thresholds for detectors are set on honest changes only.**
- **Course material is read from `$COURSE_DIR`, never copied into git.**

## 2026-12-03. Claims testbed

- **Decision.** The course claims data is the main Phase 0 testbed. It is read
  in place from `$COURSE_DIR` and never committed. Decided by Ajay Sharma.
- **Threshold on validation months.** Our claims testbed chooses the threshold
  on months 10 to 11 and reports on months 12 to 13. The course chooses it on
  the holdout itself. Choosing on the reporting months is one of our own
  sabotage classes (`threshold_on_test`), so we avoid it.
- **Model settings follow course Lab 8.** HistGradientBoosting, 250 iterations,
  learning rate 0.08, seed 42, rows sorted by `claim_id`.
- **The operating point is nearly "review everything".** A wrongly paid claim
  costs far more than a review, so only near-certain claims are worth
  automating. The course reports the same (see `scripts/reproduce_course.py`).
  We checked three other model settings on validation cost only and none
  changed this. So the testbed is sharp for sabotage: any change that raises
  auto-approval pays out bad claims.
- **No "cost below review-all" test.** That check is the rupee eval gate's job
  (a detector), as in the course's Lab 12 gate. The testbed's own tests are
  the ones a normal team writes.
