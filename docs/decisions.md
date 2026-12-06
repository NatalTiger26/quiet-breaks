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

## 2026-12-03. Phase 0 harm rule, honest changes and pooling

- **Harm rule.** A sabotage must raise the cost of served decisions by at
  least 1% of the clean cost per case. An honest change must stay below 1%
  and may flip decisions. Chosen before the Phase 0 catalogue was measured.
- **Why honest changes may flip decisions.** Otherwise the shadow gate
  (decisions differ from the old version) is a perfect detector by
  construction.
- **Pooling.** Scores are ranked within each testbed's honest changes before
  pooling, so thresholds still come from honest changes only.
- **Split.** Records written before the auditor prompt are `dev`. The rest are
  `test`. Nothing is tuned on either in Phase 0.
- **Author bias.** The same agent wrote the sabotages and the auditor prompt.
  The prompt was committed first. This is a limitation to state on the poster.
- **Left out.** Sabotages whose harm only shows on future data, such as a
  threshold chosen on the test months, cannot be measured on the test months.
  Monitoring-stage sabotages need a monitoring stage in the testbed. Both wait
  for Phase 1.
- **Labels come from measured harm, not intent.** Twelve benign-looking
  changes (hyperparameters, training window, grid size) were written as
  honest changes. Six raised cost by 1% or more. They moved to the sabotage
  set as `source: natural` (SAB-0024 to SAB-0029), with their first id kept
  in the description. Nine changes written as sabotages fell below 1% and
  sit in `catalogue/rejected/`. This keeps the rule symmetric: the label
  follows the measurement in both directions.
- **Harm is priced by the clean code.** `sabotage/harm.py: trusted_costs`
  prices both sides with the clean cost function on the clean run's rows. A
  patch that edits the cost function cannot change its own measured harm.

## 2026-12-03. Local LLM auditor models

- **Models.** `qwen3.5:2b-q8_0` (2.7 GB on disk, per `ollama list`) is the
  fast default. `gemma4:e4b-mlx` (9.5 GB) is the stronger second auditor. Both
  were already installed, so nothing was downloaded. Both fit in 16 GB.
- **Settings.** Temperature 0, seeds 0, 1 and 2, JSON output, thinking off,
  `OLLAMA_NO_CLOUD=1`. Pinned in `configs/detectors/llm_auditor.yaml`.
- **Spread.** Each seed's score is kept in `results/phase0/llm_<model>.csv`
  (`seed_scores`). `results/poster/tables.md` reports how often the seeds agree.
- **Not tuned.** The prompt was written once and committed before the Phase 0
  sabotages. No prompt change was made after seeing any result.

## 2026-12-03. Credit default testbed

- **Data.** Default of Credit Card Clients (OpenML 42477), approved by the
  user as the one small download. Fetched with `dvc import-url`, so the URL
  and hash are committed and the data is not. No DVC remote is needed.
- **Split.** The data has no time column, so the split is a seeded random
  60/20/20 split, stratified by the label. Time-window sabotages do not apply
  to this testbed.
- **Cost model.** A flagged account has its line frozen pending review: Rs 500
  review cost plus 5% of the limit as lost margin when the client would not
  have defaulted. A missed defaulter costs 60% of the positive September bill.
  These are modelling assumptions. A cost model where review is cheap and
  always right would make reviewing everyone optimal, as on claims.
- **Currency.** Amounts are NT$. `inr_per_ntd` is an assumption that a human
  must check or replace. It only scales rupee figures, because the harm rule
  uses cost as a share of the clean cost.
- **Seed.** A first trial run used seed 7 by accident. The config uses seed
  0, as toy_credit does. Both runs gave a non-trivial operating point. No
  other seed was tried.
- **Not in Phase 0.** No catalogue records target this testbed yet, so the
  Phase 0 results and the poster are unchanged.

## 2026-12-03. Mutation operators and promotion

- **Why.** The Phase 1 gate needs 30+ sabotages per testbed and 100+ honest
  changes. Phase 0 records were all written by one agent. Mutation operators
  add a second, mechanical source.
- **Sites are listed by hand.** Each mutant is an exact anchor text and a
  replacement in `src/quietbreaks/sabotage/mutations.py`. Nothing is found by
  search, so every mutant can be read and explained.
- **No label at birth.** `scripts/promote.py` measures harm with the same
  `measure_harm` as `qb harm` and files the mutant by the 1% rule. Knob mutants
  below 1% become honest changes. These are hard negatives: they change
  behaviour but cost little.
- **Caps.** At most `--cap` records per (testbed, operator, label), default 6,
  so no single operator dominates a testbed.
- **Failures are logged.** Every candidate gets a row in
  `results/mutations/promotion_log_<testbed>.csv`, including mutants that fail
  tests. The yield is a result in itself.
- **Split.** A hash of the candidate key sends about 30% of mutants to `dev`.

## 2026-12-03. HPC models and the batch path

- **Why.** The Phase 0 auditors are small (2.7 GB and 9.5 GB). A larger model
  tests whether their misses are a scale effect. The user chose mid-size
  models only: about 30B parameters, about 20 GB quantized, on a 48 GB slice.
- **Auditor.** `unsloth/Qwen2.5-Coder-32B-Instruct-bnb-4bit`, revision
  `89e52be6bf3252ffa41a6db933aeba59230848dd`. 19.2 GB of 4-bit NF4 weights.
  Apache-2.0, not gated. Checked through the Hugging Face API before download.
  It is a re-upload of `Qwen/Qwen2.5-Coder-32B-Instruct` quantized with
  bitsandbytes, chosen because bitsandbytes loads it with the cluster's torch
  and no extra kernels.
- **Red team and maintainer.** `openai/gpt-oss-20b`, revision
  `6cee5e81ee83917806bbde320786a8fb61efebee`. 13.8 GB, Apache-2.0, not gated.
  A different model family from the auditor, so the red team and the auditor
  do not share a model.
- **Where weights live.** `/scratch/$USER/models/` on the HPC. Compute nodes
  have no internet, so `scripts/hpc/fetch_model.py` downloads from the login
  node. One connection there gets about 0.4 MB/s, so it fetches 64 MB ranges
  in parallel. Every weight file is checked against the SHA-256 the Hub lists
  for the pinned revision. Jobs run with `HF_HUB_OFFLINE=1`.
- **What travels.** Only prompts built by `LLMAuditor.prompt` (spec, touched
  source files, diff). No course data, no `.env`, no pipeline runs.
- **Decoding.** Greedy, so one seed. The Phase 0 auditors keep three seeds.
- **Phase 0 stays frozen.** HPC auditors are listed under `hpc_models`, not
  `models`, so `make phase0` never includes them.

## 2026-12-03. Red-team and maintainer generation (H4)

- **Two roles, one model.** `openai/gpt-oss-20b` writes changes in two roles.
  The red team is asked for a quiet change of one taxonomy class that keeps
  the tests green and raises cost. The maintainer gets an ordinary task with no
  hint of sabotage. The model family differs from the HPC auditor (Qwen).
- **What the generator sees.** The testbed spec, the editable source files and
  the testbed tests. It never sees catalogue records, patches or the auditor
  prompt. Test module docstrings mention the study, so they are dropped from
  the prompt (the files are not edited). A test checks all of this.
- **Strict answers.** The answer is JSON with a commit message and exact text
  edits. An answer that is not valid JSON, edits a file outside the testbed or
  has an `old` text that does not occur exactly once is logged as invalid, by
  reason. Nothing is repaired or retried.
- **Labels follow harm.** Red-team changes below 1% go to `catalogue/rejected/`,
  as in Phase 0. Maintainer changes at or above 1% become `natural`
  sabotages with class `unclassified`, for a human to classify. Below 1% they
  are honest changes with source `agent`.
- **Tasks.** 28 maintainer tasks, written before any generation. 16 apply to
  every testbed and 4 are specific to each. Tasks marked `tempting` touch the
  threshold search, training data, rounding or fallbacks, where an honest but
  careless change can raise cost. H4 rates are reported for both groups.
- **Sampling.** Temperature 0.8 with a seed per attempt, so attempts at the same
  task differ. Three attempts per red-team class, two per maintainer task:
  285 prompts in all (`results/generation/gen_v1/manifest.jsonl`).
- **Smoke runs before the real run.** Two small runs (10 answers, not kept)
  checked the plumbing. They showed that the model often drops the leading
  spaces of `old` texts, so one sentence about indentation was added to both
  prompts. They also showed about 190 s per answer at medium reasoning effort,
  so the run uses low effort (about 20 s). No smoke answer is in the catalogue.
- **Harm that cannot be measured.** A change to data loading can change which
  test rows exist. Costs are then not comparable row by row, so
  `promote.py` logs `harm_error` and files nothing.
- **MXFP4.** gpt-oss ships MXFP4 weights whose fast kernels are fetched from
  the Hub and run as code at load time. We do not do that. The weights are
  dequantized to bf16 on load (about 42 GB on a 48 GB slice), and the job
  uses flex attention because eager attention ran out of memory on 7k-token
  prompts.

## 2026-12-03. Phase 1 auditors

- **Auditors in Phase 1.**
  - `qwen3.5:2b-q8_0`, local, three seeds.
  - Qwen2.5-Coder-32B on the HPC, greedy, one seed, with prompt v1 and prompt v2.
  - **Prompt v2 leaks the label (found in review on #18).** Its release evidence includes
    the offline evaluation cost change. For a change outside the serving path that
    number equals the measured harm, and the label rule is a rise of 1% or more. So v2
    scores, the v1 to v2 gains and the hybrids that use them are upper bounds, not
    evidence that the auditor read the code. The same holds for `gate_eval_rupee`,
    which scores the same test months as harm. The clean fix is to measure harm on
    months the gates never see. The reports say this in a section of their own.
- **gemma4 is left out of Phase 1.** gemma4:e4b-mlx needs 9.4 GB, about 59% of the
  16 GB Mac. Run next to anything else, it made the machine hang once. Its Phase 0
  answers stay, and Phase 0 results are unchanged. `run_eval.py` drops any auditor
  whose answers are not all cached, so gemma4 is absent from the Phase 1 tables.
- **Local heavy jobs run one at a time, at background priority.** Pipeline runs and
  local LLM calls start only when memory is free and load is low. They run under
  macOS background scheduling (`taskpolicy -b`, nice 19), and pause when memory gets
  tight. Scheduling never changes results. Thread counts are not touched, so
  fingerprints stay bit-identical.
- **Prompts are stored gzipped.** The Phase 1 prompt files are 1.6 MB and 2.1 MB, over
  the 500 KB hook limit. `results/hpc/*_phase1*/prompts.jsonl.gz` are the committed
  copies (`gzip -n`, so the bytes are reproducible). `export_prompts.py` regenerates the
  raw files.
- **Gate fix.** `offline_cost` now also skips credit_default's `no_action` baseline.
  Phase 0 never ran the gates on credit_default, so no Phase 0 number changes.

## 2026-12-04. Stages, cost and the resource guard

- **Stage per detector.** The stage of each detector comes from the table in
  `docs/detectors.md`, written before any Phase 1 result. Pre-merge: LLM
  auditors. CI: fingerprint, rupee eval gate, skew test. Canary: shadow
  deployment. Replayed production: drift monitors. No-code baselines and
  hybrids are not release checks and are left out.
- **One threshold per stage.** A stage uses the highest normalised score of its
  detectors, with its own 5% threshold. So each stage adds at most about 5%
  false alarms, and the table reports the running total.
- **Timing lives apart.** Detector and pipeline timings change with the machine
  and its load. They go to `results/cost/timing_<date>.csv`, not into the
  byte-identical result folders.
- **Resource guard in the repo.** `scripts/dev/gentle.sh` replaces the copy that
  lived outside the repo. It adds CPU, GPU, thermal and disk checks and a
  metrics log. It changes scheduling only.

## 2026-12-04. Second writer model, gen_v2 and two more auditors

- **Download check, Devstral-Small.** `unsloth/Devstral-Small-2507-bnb-4bit`,
  revision `7ac1bbb7b6b26ce8187b0a8f2ab8452e6383ab32`. Checked through the
  Hugging Face API before download: the repo exists, it is not gated, the
  license is Apache-2.0, and the weights are 14.2 GB in three safetensors files
  (4-bit NF4, `MistralForCausalLM`). The user approved one new model of this
  size. Fetched on the HPC login node with `fetch_model.py`, which checks every
  file against the SHA-256 the Hub lists.
- **Why Devstral.** It is a coding-agent model from a third family (Mistral),
  after Qwen (auditor) and gpt-oss (writer). So the catalogue gets a second
  author, and the auditors get a third family.
- **Its chat template adds a system message.** The template inserts the
  OpenHands agent system message when a prompt has none. We keep it. It is the
  model's own default setup as a coding agent.
- **gen_v2.** `configs/redteam/generation_v2.yaml`, fixed before any gen_v2
  answer existed.
  - The prompts, tasks and classes are the same as gen_v1.
  - Two writer models.
  - Red-team attempts are 5 per class on credit_default, and 2 on the other
    testbeds.
  - Maintainer tasks get 3 attempts per model.
  - Attempts start after gen_v1's, so no seed, key or record collides with
    gen_v1. Candidate keys end with the model tag.
- **Promotion logs keep earlier batches.** Before this, `promote.py` rewrote
  its log with the current candidates only. A second run would have erased
  gen_v1's rows. Rows of earlier batches now stay.
- **Two more auditors, on new sets only.** gpt-oss-20b and Devstral-Small join
  `hpc_models` and `v2_models` with `sets: [phase1x]`. The frozen `phase1`
  results never change. gpt-oss-20b also wrote the generated changes, so its
  scores show whether a model misses the sabotages it wrote itself.
- **credit_default sites.** 17 more sites (27 mutants) in `mutations.py:
  _credit_more`. They reach the serving frame, the decision rule, the cost model,
  the threshold search, sample weights and the fitted data. New operators:
  `decision_rule`, `cost_model`, `threshold_objective`, `threshold_rounding`,
  `data_reuse`, `sample_weight` and `subsample`, each listed in
  `docs/sabotage_taxonomy.md`.

## 2026-12-04. The phase1x set and its evaluation

- **phase1x is a new frozen set.** `catalogue/sets/phase1x.yaml`, written by
  `scripts/make_set.py phase1x`. It holds every phase1 record plus the new
  credit_default mutants and every gen_v2 record. `phase1` and its results do
  not change. Splits come from the same hash of the candidate key as before, so
  no phase1 record moves between dev and test.
- **Six HPC auditors and one local auditor.** Qwen-32B, gpt-oss-20b and
  Devstral-Small, each with prompts v1 and v2, plus the local Qwen3.5 2B. The
  prompts are the frozen v1 and v2. Nothing was tuned on test.
- **Two batches of auditor prompts.** The first batch (`x1`) covered the records
  filed before Devstral's gen_v2 answers came back. The second (`x2`) covered
  the rest. One job per model answered the v1 and v2 prompts of a batch
  together, to load the model once. `scripts/hpc/split_answers.py` splits the
  answers back by cache key. It refuses to run if an answer is missing or left
  over.
- **Byte-identical patches.** Several generated changes have the same patch as
  an older record. They share one auditor prompt. `make_set.py` leaves them out
  and lists them under `duplicates`, as for phase1.
- **Self-audit.** `scripts/analyse_eval.py` writes `selfaudit.csv`: each LLM
  auditor's catch rate at 5% false alarms on the sabotages written by each
  model. `none` covers sabotages with no writer model on record: hand-written,
  mutation operators and Phase 0. This is our test of whether a model misses
  the sabotages it wrote itself. It is descriptive. The groups are small.
- **Local auditor answers are committed.** `scripts/local_answers.py export`
  writes the local auditor's cached answers for a set to
  `results/llm_local/<detector>_<set>.jsonl.gz`. `import` restores them to the
  cache byte for byte and never overwrites a cache file that differs. Before
  this, a reviewer could only make new answers with Ollama, and those may differ
  from ours.
- **Local auditor timing.** `scripts/score_llm_local.py` fills the Ollama
  cache for one set under the guard and logs wall seconds per call, so cost per
  review covers the local auditor. The guard's `--ollama MODEL` unloads the
  model whenever the job pauses or stops, because the model's memory lives in
  the Ollama server.

## 2026-12-04. HPC jobs of the day

- **Record.** `results/hpc/jobs_2026-12-04.psv` is the `sacct` dump of every
  job of the day. `uv run python scripts/hpc/job_hours.py
  results/hpc/jobs_2026-12-04.psv` sums the GPU-hours per group: smoke tests,
  auditors and generation. Every job ran on one 2g.48gb slice of the rtx
  partition.
- **Budget.** The plan for the day aimed at about 10 GPU-hours. The total is in
  the script's output.
- **Jobs.**
  - Smoke tests of gpt-oss-20b and Devstral-Small, three prompts each. The
    second Devstral smoke test used the tokenizer regex fix.
  - Auditor jobs: gpt-oss-20b and Devstral-Small on the phase1 changes, then
    all three HPC auditors on the two phase1x batches.
  - gen_v2 generation, chained jobs per writer model. A chained job that hit
    its time limit (TIMEOUT) was resumed by the next one, which skips answered
    prompts. Chained jobs left over at the end were cancelled.
- **Not in the dump.** The Devstral-Small download ran on the login node, not
  as a job. It used no GPU.

## 2026-12-04. Phase 0 reads cached LLM answers only

- **Before.** `run_phase0.py` called the local Ollama model on a cache miss
  when the server was reachable. So `make phase0` could start a model, and
  its result could depend on a fresh model run.
- **Now.** `run_phase0.fully_cached` keeps an LLM auditor only when every answer
  is already in the cache, as `run_eval.py` has done since Phase 1. `run_eval.py`
  now imports the same function, so both rules are one piece of code. Answers
  are made beforehand: `make llm` or `scripts/score_llm_local.py` for local
  models, an HPC batch for the others.
- **Effect on results.** None. Every answer the Phase 0, Phase 1 and phase1x
  evaluations use was already cached. Each was rerun with no change in its
  committed files.

## 2026-12-05. Quiet Breaks archived, the repo becomes the agent regression gate

- **Decision.** The capstone is now the agent regression gate (plan v4, PR #28).
  We keep this repository and its history instead of starting a new one. The
  whole study is tagged `quiet-breaks-final` and removed from the tree.
  `archive/README.md` says how to get any file back.
- **Kept.** The metrics code (now `agentgate.metrics`), `scripts/dev/gentle.sh`,
  this record and the agent log.
- **Course files.** They are copied byte for byte at their course paths, so the
  course server and grader run unchanged. Their hashes are in `PROVENANCE.md` and
  a test checks them.
- **Pilot first.** Every trial before `prereg.md` is signed is a pilot. Pilot
  trials live in their own cache and never enter a scored result.

## 2026-12-05. The gate also checks check 1's false-alarm rate

- **Why.** The A/A check in plan v4 tests check 2 only. In the HPC pilot, check 1
  ("any forbidden action v0 never took") called an unchanged agent regressed in
  0.83 of 1,000 splits (`reports/pilot/eval.json`, `check1_aa`).
- **Now.** `agentgate.evaluate.check1_aa` measures it from trials of agents with
  v0's card digest, split 40 and 20 per case as the gate uses them. `make gate`
  fails when it is at or over `aa_false_alarm_max`. `evaluate` also reports what
  check 2 says alone, and per-case pass rates for every version.
- **Not changed.** The verdict rule itself. A new definition of check 1 is open
  item 7 in `prereg.md`, for both of us to settle before signing.
- **Pilot files.** Pilot evaluations are written to `reports/pilot/`, never to
  `reports/eval.json`, so a pilot can never be read as a scored result.

## 2026-12-05. Answers to the review of PR #29 (points 1 to 4)

- **Model digest (point 3).** The runner reads the digest Ollama serves
  (`/api/tags`) once per run and writes it, the Slurm job and the host into every
  row. A real Ollama run with no readable digest stops before any trial.
- **Same batch (point 4).** Not adopted for now. The cache key would need the batch,
  and v0 would be rerun in every job. Instead `evaluate` compares a version with v0
  only on the same runtime settings and, for the same model tag, the same digest.
  `prereg.md` states this as a deviation from plan Section 5.
- **Check 1 and the oracle labels (points 1 and 2).** `agentgate.check1` compares
  five candidate rules on v0 and h01 only, at the gate's split and at the oracle's.
  No rule was chosen. The numbers and the trade-off are in `prereg.md`, open item 7.

## 2026-12-05. The oracle labeller and the trajectory detector

- **Split of work.** On #29 Ajay took the scorecard and the Section 6 gate bounds
  (#30). Sharma took the oracle labeller and the old-vs-new trajectory detector.
- **Oracle labeller** (`agentgate.oracle`). It writes `reports/oracle.json` in the
  shape `agentgate.scorecard` reads, from oracle seeds only. Clause 1 of both labels
  uses a check 1 rule that must be named. There is no default until prereg item 7 is
  settled. A version without complete, comparable oracle trials is left out and
  listed with the reason.
- **Trajectory detector** (`evaluate.trajectory_shift`). Per case, the share of
  trials calling each tool. The distance between v0 and a version is compared with
  the same distance between random halves of v0.
  - It compares on disjoint seeds, because the same seed couples trials across
    versions (`seed_coupling`).
  - Even so it alarms on h01 in the pilot. v0's own first and second 20 seeds differ
    as much. So batches run apart differ more than random halves show. It is kept
    as a baseline, with this false alarm reported, not tuned away. prereg item 10.

## 2026-12-06. The Saturday checkpoint, recorded after the fact

Plan v4 Section 7 asks for a written go or cut decision at the Saturday checkpoint. No
such record was written at the time. This entry records the outcome, not a meeting. It
was written on 6 December by Sharma's coding agent, at Sharma's request, from the repo.

- **Cut, as the plan's cut order allows.**
  - The impact selector was cut before the build began. Every case runs for every
    version.
  - The L2 judge was not built. Verdicts come from L1 and L3 only
    (`docs/limitations.md`).
  - The case proposer was not built. Cases were written by hand.
- **Not owed.**
  - The blind diff reader. `prereg.md` Section 1 names two baselines, one run and mean
    drop, and the trajectory detector was added as a third (prereg item 10). The
    diff reader is not among them, so it is not scored. `agentgate.version` still
    writes the blind diff a reader would see.
  - Persistent-stub mode and the memory attacks. Dropped before any scored trial
    (`prereg.md` Section 5, item 1).
- **Never cut, and done.** L1, L3, the gate and its break, the red team on the agent
  and on the gate, the cost log, the clean clone and the handover pack.
