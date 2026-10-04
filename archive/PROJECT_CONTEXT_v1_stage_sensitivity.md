# Project context: Stage-level model sensitivity in Graphiti memory

> Written 2026-10-04 from a planning conversation, so that a fresh Claude Code session can pick the project up with full context.
> Evidence tags used below:
> - **[read]** the source page was opened and read in full
> - **[excerpt]** taken from a search-result excerpt only, source not opened
> - **[memory]** from model memory, not checked against any source; treat as a hypothesis
> - **[verify]** an open item that must be confirmed before relying on it

---

## 1. Summary

We want to publish a small, honest empirical paper on **which steps of Graphiti's memory-building pipeline actually need a large language model**.

Graphiti is an open-source temporal knowledge-graph memory engine for AI agents. Every message the agent ingests triggers LLM calls that extract entities and facts and decide how they relate to what is already stored. That ingestion is the main cost and the main point of failure. Graphiti's README warns that very small models often break its structured-output requirements.

The plan: run Graphiti on a public benchmark (LoCoMo), swap the model used at each pipeline stage one at a time (large to small), and measure how accuracy, cost and reliability change. If the sensitivity is concentrated in one or two stages, we test a mixed setup (large model only there) and report the accuracy-versus-cost trade-off.

Working title: *Where Does the Money Go? Stage-Level Model Sensitivity in Temporal Knowledge-Graph Memory.*

Realistic target: an arXiv preprint and/or a workshop paper. This is a measurement study, not a new method.

---

## 2. Owner constraints and working agreements

**What the owner needs**
- A paper that can actually be published, built around an idea that is implementable and not overly complex.
- Evidence for every claim: numbers, confidence intervals, tables and one main figure.
- Honesty about how strong the paper would be.

**Hard constraints**
- **No dataset building or annotation.** Only public benchmarks and existing code.
- Easy to implement: wrap and measure existing tools rather than invent new systems.
- Keep API spend low and predictable.
- The owner does not want a week-by-week schedule. Use ordered checklists and decision gates instead.

**Communication preferences:** concise, to the point, no padding, state uncertainty plainly.

**Rules for the agent working on this**
1. Before any run that costs money, estimate tokens and dollars from a pilot and ask the owner to approve a budget.
2. Never fabricate or "round up" results. If a number was not measured, say so.
3. Pin versions of everything (Graphiti, graph database, models, datasets, harness commit) and record them with each run.
4. Log every LLM call to disk (see section 9). Raw outputs are the evidence.
5. Report negative or null results honestly; the decision gate in section 11 expects them.
6. Flag assumptions and anything tagged **[memory]** or **[verify]** instead of silently relying on it.
7. Disable Graphiti telemetry for experiments: `GRAPHITI_TELEMETRY_ENABLED=false` **[read]**.

---

## 3. The problem

1. **Ingestion is expensive.** Graphiti turns each conversation message (an "episode") into entities and facts with validity windows, and every episode ingestion makes LLM calls **[read]** (Graphiti README; a third-party write-up says the same, **[excerpt]**).
2. **Ingestion is fragile with small models.** The README says Graphiti depends on structured (JSON) output for entity/edge extraction and deduplication, that very small models frequently emit JSON that does not match the schema, and that this surfaces as ingestion failures **[read]**.
3. **Construction dominates cost across memory systems.** A 2026 Stanford systems study found that, for most LLM-based memory systems it tested, building the memory used more energy than answering 300 questions afterwards **[read]**.
4. **All-or-nothing choice today.** Teams either pay for a large model on every ingestion call or risk a corrupted memory with a small one.
5. **Unknown:** which Graphiti stages are actually fragile. If only one or two are, a mixed configuration could be cheap and still reliable. Nobody appears to have measured this stage by stage for Graphiti.

---

## 4. Background: Graphiti, as far as it matters here

**What it is:** a Python framework that builds temporal "context graphs" for agents. Facts are edges with validity windows (bi-temporal: when true in the world, and when the system learned it). Old facts are invalidated, not deleted. Everything traces back to episodes. Retrieval is hybrid (embeddings + BM25 + graph traversal) **[read]**.

**Setup facts [read]** (README, fetched 2026-10-03):
- Python 3.10+. Graph backends: Neo4j 5.26, FalkorDB 1.1.2, Amazon Neptune; Kuzu is deprecated.
- Defaults to OpenAI for LLM and embeddings (`OPENAI_API_KEY`). Extras exist for Anthropic, Groq and Gemini (`pip install graphiti-core[anthropic]` etc.).
- Quick FalkorDB: `docker run -p 6379:6379 -p 3000:3000 -it --rm falkordb/falkordb:latest`, then `pip install graphiti-core[falkordb]`.
- Concurrency is controlled by `SEMAPHORE_LIMIT` (default 10). Lower it if you hit 429 rate limits, or on local servers.
- Latest release seen: v0.29.2 (2026-06-08). Pin the exact version you use.

**Model configuration [read]:**
- `LLMConfig(model=..., small_model=..., api_key=..., base_url=...)`. There is already a `small_model` setting. **Which pipeline operations use `small_model` is unverified [verify].**
- For local servers (Ollama, vLLM, llama.cpp, LM Studio) and hosted OpenAI-compatible providers (DeepSeek, Together, OpenRouter, Fireworks), use `OpenAIGenericClient`, not `OpenAIClient`.
- `OpenAIGenericClient` has `structured_output_mode`: `"json_schema"` (default, native structured output) or `"json_object"` (plain JSON mode with the schema injected into the prompt). The README says `json_object` can be **more** reliable on local servers that accept a `json_schema` request without actually constraining output.
- Markdown ```json fences in responses are stripped automatically.
- The README's own advice for small models: use the most capable model you can run, and keep `SEMAPHORE_LIMIT` low.

**Working list of ingestion stages [memory, verify against the pinned source]:**
1. Entity extraction from the episode
2. Entity resolution / deduplication against existing nodes
3. Fact (edge) extraction between entities
4. Edge deduplication
5. Temporal extraction (`valid_at` / `invalid_at`)
6. Contradiction check and invalidation of older facts
7. Node attribute / summary updates

Community building is a separate, optional operation. The first task in the new session is to read the pinned source, replace this list with the real one, and record which stage calls which model size.

**Likely hooks for stage routing [memory, verify]:** the LLM client's `generate_response` method takes a `model_size` argument (small/medium) and, in newer versions, possibly a prompt name; prompts live in a `prompts` package and the stage logic in `utils/maintenance`. Confirm in the source before designing the router.

---

## 5. Related work and the gap

| Work | What it did | What it leaves open |
| --- | --- | --- |
| Stanford, *Agent Memory: Characterization and System Implications of Stateful Long-Horizon Workloads* (arXiv 2606.06448) **[read]** | Profiled ten memory systems (long-context, BM25, embedRAG, GraphRAG, HippoRAG v2, Mem0, SimpleMem, A-Mem, Letta, MIRIX). Swept the **construction** model (Qwen3-1.7B/8B/14B/32B and GPT-4o-mini) with the QA model and embedder held fixed. Mem0, SimpleMem and A-Mem degraded smoothly; GraphRAG held about 47-48% accuracy across the whole ladder; MIRIX failed completely at 1.7B because its pipeline needs well-formed tool calls. Conclusion: systems with strict output formats have a hard capability floor. | Graphiti was not among the ten, and the model was swapped for the whole pipeline, not stage by stage. |
| BudgetMem (ICML 2026) **[excerpt]** | Splits memory extraction into modules (filter, entity, temporal, topic, summary) with low/mid/high tiers and trains a router (PPO) to pick a tier per module as each question arrives. | Works at question time, uses its own pipeline, not tied to Graphiti. Ours is a fixed build-time assignment. |
| *Cost and accuracy of long-term graph memory in distributed LLM-based multi-agent systems* (arXiv 2601.07978) **[excerpt]** | Compared Graphiti and Mem0 on LoCoMo. Graphiti cost about 40% more (unconstrained run) and about 32% more tokens (constrained run); no statistically significant accuracy difference. | Does not ask where Graphiti's cost goes or which steps could use a cheaper model. |
| Graphiti's own `model` / `small_model` config **[read]** | Built-in two-tier split. | Unknown which steps use the small one, and nobody has tested if it is the right split. We must show a stage-level split beats this built-in option. |
| MemTrace (arXiv 2605.28732) **[excerpt]** | Error taxonomy for memory systems: annotation, LLM-as-judge, extraction, update, deletion, retrieval, response errors. | Useful as a ready-made framework for classifying our failures (see section 7.5). |
| Chain-of-Memory (arXiv 2601.14287) and LightMem (arXiv 2604.07798) **[excerpt]** | Argue that complex construction costs a lot for marginal gains; LightMem builds memory with small language models. | Different systems; cite as context for "construction is costly". |

**The gap we target:** which Graphiti stage breaks when its model shrinks, and whether keeping a large model on only that stage recovers most of the accuracy at a fraction of the cost.

**Novelty caveat:** the search that found this gap was not exhaustive. Do a final literature check (section 14) before investing heavily.

---

## 6. Research questions, hypotheses and the shape of the claim

**Research questions**
- **RQ1.** How much accuracy and reliability does Graphiti lose when every stage uses a small model?
- **RQ2.** Which stage accounts for most of the loss?
- **RQ3.** Does a large model on only the sensitive stage(s) recover most of the accuracy at a fraction of the cost?
- **RQ4.** On small models, does `json_object` mode beat the default `json_schema` mode?

**Hypotheses** (to be tested, not assumed)
- H1: all-small causes a clear accuracy drop and many format failures.
- H2: the loss is concentrated in a small number of stages (likely the ones with strict schemas or the hardest judgments, such as deduplication and contradiction/invalidation).
- H3: a large model on those stages recovers most of the accuracy for a small share of the cost.

**The claim, if the data supports it:** *"On LoCoMo, in Graphiti's ingestion pipeline, sensitivity to model size is concentrated in stage(s) X. Using the large model only there keeps Y% of the accuracy at Z% of the cost."* Fill X, Y and Z only from measurements.

**What we may not claim:** that this holds for other benchmarks, other graph engines or other Graphiti versions; or that a small model is "as good" unless the confidence interval supports it.

---

## 7. Experimental design

### 7.1 Controls (hold fixed across all runs)
- Same answering LLM, same embedder, same reranker/search settings, same judge(s), same prompts.
- Only the **ingestion-time** model per stage changes. (This mirrors the Stanford sweep, which held QA and embedding fixed.)
- Temperature 0 for ingestion calls where possible; record seeds and model versions.
- LLM-driven extraction is not perfectly deterministic, so repeat the key configurations at least 2-3 times and report spread.

### 7.2 Model tiers
- **Large:** a strong hosted model (the harness's default is a sensible choice).
- **Small:** one or more of: Qwen3-8B and Qwen3-1.7B (to line up with the Stanford ladder), a cheap hosted model, or a local model via Ollama/vLLM.
- Which exact models, and the dollar budget, are **pending owner decisions** (section 14).

### 7.3 Experiments

| ID | What we change | Question | What we report |
| --- | --- | --- | --- |
| E0 | Nothing: Graphiti with the large model everywhere; plus Mem0, plain RAG, full-context as references | Reference points | Accuracy per category, build cost |
| E1 | All stages on the small model | RQ1 | Accuracy drop, format-failure rate, graph statistics |
| E2 | One stage at a time on the small model, the rest large | RQ2 | Accuracy drop and failure rate per stage |
| E3 | Large model only on the sensitive stage(s), small elsewhere | RQ3 | Accuracy against cost versus E0 and E1 |
| E4 | `json_object` vs. `json_schema` on small models | RQ4 | Failure rate, accuracy |
| E5 (optional) | Cascade: try small first, escalate to large when output fails schema validation | A simple method built on the measurements | Accuracy against cost |

**Scale control:** run the stage-by-stage experiments (E1, E2, E4) on 3-4 conversations; run the final comparison (E0, E3, E5) on all 10.

### 7.4 Also compare against the built-in knob
Run Graphiti with its own `model` + `small_model` split as an extra baseline. The paper must show that the stage-level assignment beats (or at least explains) the built-in one.

### 7.5 Optional strengtheners (pick one or two, not all)
- **S1: second benchmark.** LongMemEval-S, especially its knowledge-update and temporal-reasoning categories. These test exactly what Graphiti's invalidation is for, and would let the paper ask whether the temporal machinery survives downsizing.
- **S2: more small models** from two or three families.
- **S3: cascade and release.** Package the stage router and cascade as a small pip-installable tool and offer it upstream. Graphiti has about 29k GitHub stars **[read]**.
- **S4: comparability with Stanford.** Their profiling harness is open source (Apache-2.0) and new systems plug in through a named handler **[read]**. Adding Graphiti as an extra backend would put your numbers on the same Qwen3 ladder. Hardware energy numbers need an H100; API-only runs do not need a GPU.
- **S5: error taxonomy.** Classify failures with MemTrace's categories instead of inventing new ones.
- **S6: constrained decoding.** Test whether forcing schema-valid output on a local server (for example through vLLM) rescues small models cheaply. Untested with Graphiti **[verify]**.
- **S7: fact-faithfulness audit.** Sample extracted edges and have a judge check whether the source text supports each one, to explain *why* a stage matters.
- **S8: decision table** for practitioners: "for stage X, the smallest model that holds accuracy is Y."

---

## 8. Data and test harness

### 8.1 Benchmark: LoCoMo
- 10 long multi-session conversations; about 1,540 scored questions in categories 1-4 (single-hop, multi-hop, temporal, open-domain) **[excerpt]**. Category 5 (adversarial / refusal) is usually excluded in Mem0-style evaluations **[excerpt]**.
- Source: `github.com/snap-research/locomo` **[excerpt]**.
- Confirm the category-number-to-name mapping in whichever harness you use before reporting per-category results **[verify]**.
- **Known problems [read]:** a public audit found 99 wrong answers in the 1,540-question key (6.4%) and a judge that accepted about 63% of intentionally wrong "vague but on-topic" answers. Audit and scripts: `github.com/dial481/locomo-audit`. A cleaned variant, `LoCoMo_refined`, exists **[excerpt]**.
- **Consequence for us:** treat LLM-judge scores as noisy, report confidence intervals, and consider a sensitivity check that drops the audited-wrong questions.

### 8.2 Existing test harness: `dmas-memory`
Repo: `github.com/wolffbe/dmas-memory` **[read]**. It accompanies arXiv 2601.07978 (the README cites an IEEE COMPSAC 2026 publication).
- Runs **Graphiti, Mem0, cognee, plain RAG and full-context** on LoCoMo.
- Docker Compose stack; services include coordinator, responder, memory, qdrant, neo4j, litellm proxies, benchmark, langfuse, toxiproxy and ollama.
- Judging: **majority vote of three LLM judges**. Cost tracking and a notebook (`experiments/analysis/results.ipynb`) that rebuilds every table and figure, including a Pareto frontier.
- Commands: `make build`, `make start`, `make experiment-test CONV=0` (smoke test, about an hour), `make experiment BACKENDS="graphiti"`. Knobs: `CONV MODE BACKENDS QUESTIONS MESSAGES Q_PER_TYPE QUESTION_TYPES KEEP_STATE`. Results land in `experiments/results/{backend}_{mode}.csv`.
- Needs Docker, Docker Compose, GNU Make, an OpenAI API key and about 12 GB RAM.
- It also injects network latency and bandwidth limits (a "constrained" mode). **We only need the unconstrained mode.**
- **License:** the repo has a `LICENSE.txt`; its type was not checked **[verify]**.

**Decision for the new session:** the harness is built around a distributed multi-agent network testbed, which may be heavier than we need. Two options:
1. Fork it and add the stage router inside the Graphiti backend (fastest if it is easy to modify).
2. Write a lightweight harness (a Python script) that reuses its dataset loading and judge prompts, calls Graphiti directly, and logs per-call data.
Decide after reading its Graphiti backend code. Prefer whichever gives per-stage logging with the least friction.

### 8.3 Optional: Stanford profiling harness
`github.com/Tambe-Lab/agent-memory-profiling` (Apache-2.0, archived on Zenodo) **[read]**. Provides phase-aware cost and energy profiling, the Qwen3 ladder and a construction-LLM sweep pass. Useful for S4.

---

## 9. Implementation plan (ordered checklist, no calendar)

1. **Environment.** Create the repo and a virtualenv; install `graphiti-core` with the chosen graph backend; start the graph database; disable telemetry. Record all versions.
2. **Map the pipeline.** Read the pinned Graphiti source. Produce a table: stage, function, prompt, which `model_size` it requests, what output schema it needs. Replace the working list in section 4.
3. **Reproduce a baseline.** Ingest one LoCoMo conversation with the large model; answer its questions; judge. Confirm numbers look sane against the harness's own results.
4. **Build the stage router.** A thin wrapper around Graphiti's LLM client that picks a model per stage from a config file (stage name to model). Requirements:
   - Per-stage model assignment via config, no code changes between experiments.
   - Optional cascade: small first, escalate on validation failure.
   - **Logging for every call**, as JSON lines: run id, conversation id, episode index, stage, model, prompt tokens, completion tokens, latency, retries, schema-validation result, final success or failure, truncated raw output.
5. **Instrument failures.** Count: first-attempt schema failures, retries, calls that ultimately failed (episode dropped or partial), and "silent" failures (valid JSON but empty or much smaller extraction than the large-model run, for example far fewer entities).
6. **Graph statistics per build.** Nodes, edges, invalidated edges, duplicate-node rate (for example by embedding similarity of entity names), and optional edge overlap with the all-large graph.
7. **Pilot** (section 11): one conversation, all-large versus all-small.
8. **Decide** using the decision table, then run E1, E2, E4 on 3-4 conversations.
9. **Pick sensitive stage(s)**, run E3 (and optionally E5) on all 10 conversations, plus baselines. Repeat key configs 2-3 times.
10. **Analysis.** Notebook that produces Table 1, Figure 1 and Table 2 (section 10). Save raw CSV/JSONL alongside.
11. **Write-up and release.** Code, configs, prompts, raw logs.

Keep a `results/` folder with one subfolder per run, a `configs/` folder, and a short `RUNLOG.md` noting what was run, with which versions and what it cost.

---

## 10. Metrics and statistics

**Metrics**
- **Accuracy:** LLM-judge accuracy (majority of three judges, as in the harness), overall and per question category.
- **Cost:** tokens and dollars to build the graph per conversation, plus wall-clock time. For local models define cost explicitly (for example tokens times a stated reference price, or GPU-hours) and say so in the paper.
- **Reliability:** share of ingestion calls that fail schema validation, per stage and model; retries; dropped episodes; silent-failure rate.
- **Graph fidelity (proposed):** statistics from step 6 compared with the all-large graph.

**Statistics**
- 95% confidence intervals by **resampling conversations** (cluster bootstrap), not questions, because questions within a conversation are not independent. With only 10 conversations the intervals will be wide; say so.
- Paired comparisons between configurations on the same conversations and questions.
- Report spread across repeated builds.

**Paper exhibits**
- **Table 1:** per stage, the accuracy drop, cost change and failure rate when only that stage uses the small model.
- **Figure 1:** accuracy against cost (Pareto plot) for E0, E1, E3, the built-in `small_model` split and the baselines.
- **Table 2:** final configuration versus all-large, all-small, Mem0 and plain RAG, per question category.

---

## 11. Go/no-go pilot and decision table

Run **one** LoCoMo conversation with all-large and all-small ingestion before committing. One conversation is noisy, so the pilot is a sanity check, not proof. The 2-point threshold below is our own rough cut, not a standard.

| Pilot result | Meaning | Decision |
| --- | --- | --- |
| All-small within about 2 points of all-large | A small model is enough; the story shrinks to "just use small", a thin result | Continue only with the cost-and-reliability angle, or switch project |
| All-small collapses | Some stage is fragile; the stage split becomes the story | Go |
| Every single-stage swap hurts about equally | No stage stands out; this framing has no paper | Switch to the backup or an alternative (section 13) |

**Backup project (same harness):** vary Graphiti's search settings per question type. Graphiti ships 16 search recipes and several rerankers (RRF, MMR, cross-encoder, node distance, episode mentions) **[read]**. Build each graph once and reuse it for every run, so it is cheaper than the main study.

---

## 12. Honest assessment

- **Level:** a useful empirical study, not a novel method. Realistic target: workshop paper or arXiv. A main-track paper is unlikely as it stands. Acceptance cannot be predicted.
- **Weak points a reviewer will raise:**
  - Only 10 conversations, so wide confidence intervals.
  - LLM-judge noise (and the LoCoMo answer-key errors above).
  - One benchmark and one engine version.
  - "Use a cheap model for easy steps" is well known; the contribution is the measurement on a widely used engine.
  - The built-in `small_model` setting must be beaten or explained.
  - Novelty risk: the gap search was not exhaustive.
- **What raises the paper's value:** S1 (temporal categories on LongMemEval-S), S3 (released tool plus cascade), S4 (comparability with the Stanford study) and S7 (explaining *why*).
- **Possible venues:** agent-memory or efficiency workshops. An ICLR 2026 Workshop on Memory for LLM-Based Agentic Systems existed **[excerpt]**; check for a successor and for deadlines.

---

## 13. Alternatives if this does not pan out

All use existing data and code. Verified details and caveats:
1. **Can you trust a graph-memory score?** Build-to-build variance, a corrected LoCoMo key and judge agreement for Graphiti, Mem0 and RAG. Audits already exist, so the new part is variance in graph memory.
2. **Graphiti on STALE** (arXiv 2605.06527, 400 implicit-conflict instances; the best model tested scored 55.2% overall **[read]**): does Graphiti's fact invalidation catch changes that are never stated outright? STALE already has follow-up papers, and it is unclear whether Graphiti was among its tested frameworks **[verify]** (check its section 4.4).
3. **Graphiti in Russian on RUMBA** (arXiv 2607.21447; 1,543 questions, 85 dialogues, aligned English subset; the original compared Russian and English with different judges **[excerpt]**). Data release not confirmed **[verify]**.
4. **Graphiti on Veracium** (arXiv 2607.21962; a long-horizon benchmark where memory-system rankings flip as history grows; library, generator and harness released **[read]**). Small benchmark: 6 users, 9 weeks, 108 questions.

Avoid: memory poisoning of graph memory (several dedicated attack papers already exist **[excerpt]**) and generic "agentic graph traversal" memory systems (crowded **[excerpt]**).

---

## 14. Open items and unverified assumptions

- [ ] **Graphiti stages and `small_model` usage:** read the pinned source and fix section 4 (**[verify]**).
- [ ] **dmas-memory license** and permission to fork; decide fork versus lightweight harness.
- [ ] **Models and budget:** choose the large model, one to three small models, hosted versus local, and the dollar cap.
- [ ] **LoCoMo category mapping** in the chosen harness.
- [ ] **Final literature check:** search for per-stage or per-module model studies on Graphiti or Zep, for example "Graphiti small model ingestion", "per-stage LLM routing agent memory construction", "memory construction model downsizing".
- [ ] **Venue and deadlines.**
- [ ] **Division of work** between the owner and their collaborator.
- [ ] **Whether `json_object` / constrained decoding behave as the README suggests** for the chosen small models.

---

## 15. Starter prompt for the new Claude Code session

Paste this after placing this file in the repo root:

> Read `PROJECT_CONTEXT.md` fully. We are doing the Graphiti stage-sensitivity study. Follow sections 2 and 9. First: (1) set up the environment with pinned versions and telemetry disabled, (2) read the pinned Graphiti source and replace the stage list in section 4 with the real one, including which stages request the small model, and (3) report back with that table and your recommendation on forking `dmas-memory` versus writing a lightweight harness. Do not start any run that costs money before giving me a token and dollar estimate and getting my approval.

---

## 16. Sources

- Graphiti README **[read]**: https://github.com/getzep/graphiti
- dmas-memory test harness **[read]**: https://github.com/wolffbe/dmas-memory
- Stanford, Agent Memory: Characterization and System Implications **[read]**: https://arxiv.org/html/2606.06448v2
- Stanford profiling harness (named in the paper's artifact appendix): https://github.com/Tambe-Lab/agent-memory-profiling
- Cost and accuracy of long-term graph memory (Graphiti vs. Mem0) **[excerpt]**: https://arxiv.org/html/2601.07978v1
- BudgetMem **[excerpt]**: https://viktoraxelsen.github.io/BudgetMem/
- Zep paper (Graphiti's design) **[excerpt]**: https://arxiv.org/abs/2501.13956
- LoCoMo (ACL 2024) **[excerpt]**: https://aclanthology.org/2024.acl-long.747/
- LoCoMo audit **[read]**: https://penfieldlabs.substack.com/p/we-audited-locomo-64-of-the-answer and https://github.com/dial481/locomo-audit
- Graphiti search docs **[read]**: https://help.getzep.com/graphiti/working-with-data/searching
- STALE **[read]**: https://arxiv.org/html/2605.06527v1
- RUMBA **[excerpt]**: https://pith.science/paper/2607.21447
- Ground Truth First (Veracium) **[read]**: https://arxiv.org/html/2607.21962
- MemTrace **[excerpt]**: https://arxiv.org/pdf/2605.28732
- Chain-of-Memory **[excerpt]**: https://awesomepapers.io/ai-agents/papers/2601.14287
- LightMem **[excerpt]**: https://arxiv.org/html/2604.07798v3
