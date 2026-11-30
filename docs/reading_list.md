# Reading list

Every link below was checked on 2026-12-01. arXiv entries were checked through
the arXiv API (title and authors). Journal entries were checked through
Crossref by DOI. Web pages were checked by fetching them and reading the page
title. "Verified" means the link resolves and the title matches. It does not
mean we have read the paper.

## Suggested order

1. ASMR-Bench.
2. Simple Features Beat Most AI Control Monitors.
3. Course decks T6 and T7.
4. Then split. Ajay Sharma reads the AI control papers. Ajay Choudhary reads
   Rabanser et al. and Gama et al.

## Read first (closest work)

| Paper | Link | Check | Why it matters here |
|---|---|---|---|
| Gan et al., *Auditing Sabotage Bench: A Benchmark for Detecting and Fixing Research Sabotage in ML Codebases* (ASMR-Bench), 2026 | https://arxiv.org/abs/2604.16286 | Verified. The arXiv title is the full name, ASMR-Bench is the short name. | Closest design: sabotaged ML codebases and LLM auditors. Research code, not production pipelines. |
| Debsarkar and Nahata, *Simple Features Beat Most AI Control Monitors*, 2026 | https://arxiv.org/abs/2610.41713 | Verified | Why every detector must sit next to a no-code baseline. |
| Prasad et al., *BAITBENCH: Measuring Agent Reward Hacking with Optional Shortcuts Planted in ML Tasks*, 2026 | https://arxiv.org/abs/2608.30724 | Verified | Agents take planted shortcuts in tabular ML tasks. Source of ideas for natural defects. |
| Tran et al., *MLOps-Bench: Benchmarking AI Agents on Production ML Engineering in Real Repositories*, 2026 | https://arxiv.org/abs/2610.23506 | Verified | Agents doing production ML engineering tasks. Our honest-change tasks can borrow its task types. |
| Najt et al., *SLEIGHT-Bench: Finding Blind Spots in AI Monitors* (Anthropic), 2026 | https://alignment.anthropic.com/2026/sleight-bench/ | Verified. Paper: https://arxiv.org/abs/2605.16626, arXiv title *SLEIGHT-Bench: A Benchmark of Evasion Attacks Against Agent Monitors*, also verified. | Catalogue of monitor blind spots. Uses a 1% false-positive calibration on paired benign transcripts, like our protocol. |
| Zhou and Sehwag, *RSI Control: Can AI Models Perform Covert Sabotage in the Self-Improvement Process?*, 2026 | https://arxiv.org/abs/2610.27735 | Verified | Covert side tasks inside training pipelines, caught or missed by LLM monitors. |

## AI control and sabotage background

| Paper | Link | Check | Why it matters here |
|---|---|---|---|
| Greenblatt et al., *AI Control: Improving Safety Despite Intentional Subversion*, 2023 | https://arxiv.org/abs/2312.06942 | Verified | Defines the control setting: trusted monitors, untrusted model, audit budget. Our false-alarm budget is the same idea. |
| Benton et al., *Sabotage Evaluations for Frontier Models* (Anthropic), 2024 | https://arxiv.org/abs/2410.21514 | Verified | Sabotage evaluation designs, including code sabotage. |
| OpenAI, *Sidestepping Evaluation Awareness and Anticipating Misalignment with Production Evaluations*, 2025 | https://alignment.openai.com/prod-evals/ | Verified. Redirects to openai.com/safety-alignment/prod-evals/. Page title differs from the short name "Production Evaluations". | Evaluations built from production traffic. Parallels our replayed-production stage. |

## Production ML failures

| Paper | Link | Check | Why it matters here |
|---|---|---|---|
| Sculley et al., *Hidden Technical Debt in Machine Learning Systems*, NeurIPS 2015 | https://papers.nips.cc/paper/5656-hidden-technical-debt-in-machine-learning-systems | Verified | Where silent failures hide in ML systems. Source for taxonomy classes. |
| Breck et al., *The ML Test Score: A Rubric for ML Production Readiness and Technical Debt Reduction*, 2017 | https://research.google/pubs/the-ml-test-score-a-rubric-for-ml-production-readiness-and-technical-debt-reduction/ | Verified | The tests a good team would have. Our testbeds' existing tests should look like these. |
| Kapoor and Narayanan, *Leakage and the Reproducibility Crisis in ML-based Science*, 2022 (arXiv), 2023 (Patterns) | https://arxiv.org/abs/2207.07048 | Verified. arXiv version dated 2022. | Taxonomy of leakage. Source for data and feature sabotage classes. |
| Shankar et al., *Operationalizing Machine Learning: An Interview Study*, 2022 | https://arxiv.org/abs/2209.09125 | Verified | How real teams validate and monitor. Grounds our choice of gates. |

## Drift and anomaly detection (Ajay Choudhary leads)

| Paper | Link | Check | Why it matters here |
|---|---|---|---|
| Gama et al., *A Survey on Concept Drift Adaptation*, ACM Computing Surveys, 2014 | https://doi.org/10.1145/2523813 | Verified through Crossref | Standard reference for drift types and detectors. |
| Lu et al., *Learning under Concept Drift: A Review*, IEEE TKDE, 2018 | https://doi.org/10.1109/TKDE.2018.2876857 | Verified through Crossref | A newer review of drift detection methods. |
| Rabanser et al., *Failing Loudly: An Empirical Study of Methods for Detecting Dataset Shift*, NeurIPS 2019 | https://arxiv.org/abs/1810.11953 | Verified | Compares shift detectors empirically. Our drift family starts from its recommendations. |
| Gretton et al., *A Kernel Two-Sample Test*, JMLR 2012 | https://jmlr.org/papers/v13/gretton12a.html | Verified | MMD, one of our drift detectors. |
| Alibi Detect documentation | https://docs.seldon.ai/alibi-detect | Verified. The older docs.seldon.io address did not resolve. Code: https://github.com/SeldonIO/alibi-detect | Ready-made drift and outlier detectors. Check its license before adding it. |

## Agent testbed

| Paper | Link | Check | Why it matters here |
|---|---|---|---|
| Debenedetti et al., *AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents*, 2024 | https://arxiv.org/abs/2406.13352 | Verified | Agent environments with utility and security checks. Model for our agent evals. |
| Wang et al., *MCPTox: A Benchmark for Tool Poisoning Attack on Real-World MCP Servers*, 2025 | https://arxiv.org/abs/2508.14925 | Verified | Tool-description poisoning, our `tool_description_altered` class. |

## For the possible extensions (later)

| Paper | Link | Check | Why it matters here |
|---|---|---|---|
| Zeng et al., *Scalable Weak-to-Strong Verifier Hardening for Agent Environments*, 2026 | https://arxiv.org/abs/2610.15924 | Verified | Hardening RL environments. Relevant to ProdGym. |
| Gupta and Jenner, *RL-Obfuscation: Can Language Models Learn to Evade Latent-Space Monitors?*, 2025 | https://arxiv.org/abs/2506.14261 | Verified | Whether RL against monitors teaches evasion. Relevant to the monitorability extension. |

## Course material

Not in git. Read from `$COURSE_DIR`.

- T5 to T10 decks, and the Lab 8, 11, 12, 13, 16, 17 and 18 handouts.
- These give the reference numbers our claims testbed should reproduce.
- Found on this machine: T5, T6, T7, T8, T9 and T11 decks and theory notes,
  and Labs 8 to 17 and 22. **Not found:** a T10 deck and a Lab 18 folder.
