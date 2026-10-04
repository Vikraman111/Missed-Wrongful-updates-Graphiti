# Project context: Missed and wrongful updates in Graphiti's temporal memory

> Last updated 2026-10-04 after a planning conversation. Written so that the owner, or a fresh Claude Code session, can pick the project up with full context.
> The previous project idea (stage-level model sensitivity) is archived in `archive/PROJECT_CONTEXT_v1_stage_sensitivity.md`.
>
> **Evidence tags**
> - **[read]**: the source text was opened and the relevant part read
> - **[summary]**: read only through an automated page summary; details may be wrong, so re-check before citing
> - **[excerpt]**: from a search-result snippet only
> - **[verify]**: an open item that must be confirmed before relying on it

---

## 1. One-paragraph summary

Graphiti is a widely used open-source temporal knowledge-graph memory for AI agents (about 29k GitHub stars). Its headline feature is **invalidation**: when a new fact contradicts an old one, the old fact is marked invalid rather than deleted. Yet on MemoryAgentBench's fact-update task, Graphiti scores **7%**, below plain BM25 keyword search (48%). Nobody has measured *why*. This project measures, with exact counts against a known answer key: (1) how often Graphiti **misses** updates (stale facts stay valid), (2) how often it **wrongly invalidates** true facts, (3) **which pipeline step** causes each failure, (4) whether the 7% is partly an **artifact of how the benchmark fed data to Graphiti**, and (5) whether the **open GitHub fixes** (and possibly our own) reduce either error.

**Working title:** *Does Graphiti Forget the Right Facts? Measuring Missed and Wrongful Invalidation in Temporal Knowledge-Graph Memory.*

---

## 2. The owner and the end goal

- **Who:** an undergraduate student.
- **End goal:** a **publishable research paper** that shows real understanding and is respected, not a "name-sake" paper. Realistic main target is a **workshop at a major conference** (NeurIPS / ICLR / ACL / EMNLP workshops on agents, memory or LLM evaluation). **ACL/EMNLP Findings** or a mid-tier main conference is possible if strengthened (see section 12). A top main track is unlikely for a study of one system.
- **Plagiarism concern:** the owner explicitly wants a genuinely new contribution. Always cite related work (section 5) and never claim others' fixes (the GitHub PRs) as ours; we *measure* them and credit their authors.
- **Practical advice already given:** find a faculty mentor/co-author if possible (feedback, credibility, arXiv endorsement); most CS arXiv categories require an **endorsement** for first-time submitters.

### Communication preferences
- Plain, simple explanations; the owner asks for short answers ("3-4 lines each max") when summarizing.
- State uncertainty plainly; give a recommendation rather than a long survey.
- No week-by-week calendar; effort estimates per phase are fine (section 11).

---

## 3. Hard constraints

- **Budget: about $10 total** for API spend. Plans costing $50+ were rejected. Graph building, embeddings and answering must run **locally**; money is only for a small strong-model reference run (about $2-5) and a reserve.
- **No dataset building or annotation.** Use public benchmarks only (MemoryAgentBench is MIT-licensed).
- **Local only**, no deployment.

### Rules for the agent working on this
1. Before any run that costs money, estimate tokens and dollars from a pilot and **ask the owner to approve**. The owner should set a **hard $10 limit** on the provider dashboard.
2. Never fabricate or round up results. If a number was not measured, say so.
3. Pin versions of everything (Graphiti commit/version, FalkorDB, Ollama models + quantization, dataset revision) and record them with each run.
4. Log every LLM call to disk as JSONL (section 9). Raw outputs are the evidence.
5. Report null or negative results honestly.
6. Disable Graphiti telemetry: `GRAPHITI_TELEMETRY_ENABLED=false`.
7. Flag anything tagged **[summary]**, **[excerpt]** or **[verify]** instead of silently relying on it.

---

## 4. Owner's machine (checked 2026-10-04)

| Part | Value | Notes |
|---|---|---|
| OS | Ubuntu 24.04.5 LTS, kernel 7.0.0-34 | |
| CPU | Intel Core 7 240H, 10 cores / 16 threads | Not a bottleneck |
| GPU | NVIDIA RTX 5050 Laptop, **8 GB VRAM**, driver 595.91, CUDA 13.2, 45 W cap | Fits up to ~8B models at 4-bit |
| RAM | **15 GB**, often only ~3 GB free; 4 GB swap nearly full | Lunar Client (Minecraft, ~4 GB) and Chrome (~2-3 GB) were the main users; close them during runs |
| Disk | ~314 GB free | Fine |
| Python | 3.12.3 (system), `uv` 0.10.8 available | Use a `uv` virtualenv |
| Ollama | 0.34.4, running as a service; user is in the `ollama` group | Installed models: gemma3:4b, qwen2.5vl:7b, llama3.2:1b, mistral, qwen3.5:2b. **Need to pull `qwen3:8b`** |
| Docker | 29.1.3 installed 2026-10-04; user in `docker` group | The current session still lacks the group (logout did not restart the user session), so use `sg docker -c "..."` until a reboot. FalkorDB v4.22.0 runs on **port 6380** (system `redis-server` occupies 6379) |
| Other tools | git 2.43, GNU Make 4.3 | |
| Power | Was on battery | **Plug in and disable sleep for long runs**; on battery the GPU throttles |
| API keys | None set | Put in `.env` in the repo root (never paste into chat) |

**Consequences:**
- Use a **lightweight Python harness** (one FalkorDB container + Graphiti + native Ollama). The `dmas-memory` harness (~10 containers, ~12 GB RAM) will not fit.
- **Free fallback for more compute:** Kaggle notebooks (16 GB GPUs, weekly quota **[verify]**) can run Qwen3-14B or larger.

---

## 5. The gap: what is known and what is missing

### What is already known
| Source | What it found |
|---|---|
| **MemoryAgentBench** (Hu et al., arXiv 2507.05257, ICLR 2026) **[read]** | FactConsolidation (FC) task, built from **MQuAKE counterfactual edit pairs** (a true fact plus a rewritten, conflicting version with a higher serial number). Context lengths 6K / 32K / 64K / 262K; **one context : 100 questions** per cell. Zep/Graphiti scored **7.0% on FC single-hop**; Zep, Mem0, Cognee and MIRIX were all fed **4,096-token chunks**. Best multi-hop score of any system is about 6-7%. |
| **"Don't Ask the LLM to Track Freshness"** (arXiv 2606.01435) **[summary]** | Used MemoryAgentBench's numbers (did **not** run Graphiti). Only **speculates** that Graphiti fails because its `resolve_edge` contradiction prompt inherits the LLM-judgment problem. Proposes deterministic `max(serial)` aggregation. |
| **FORGETEVAL / "Control-Plane Placement Shapes Forgetting"** (arXiv 2606.15903) **[read]** | Ran Graphiti (DeepSeek-V3.1 via SiliconFlow) on 385 adversarial forgetting cases: **17/242 evaluable = 7.0%** (143 N/A). paraphrase_supersession 5/38, recursive_supersession 2/39, temporal_qualifier 9/37. Scores end-to-end output strings only, not the graph state. Also reports Mem0 deletion precision as low as 43.6% **[excerpt]**. |
| **"Revoked but Still Authoritative"** (arXiv 2609.08258, Sep 2026) **[read]** | 9 scenarios, 5 systems incl. Graphiti. Graphiti **recorded the revocation in only 4/9 scenarios** from plain contradicting text, and by default **returns revoked facts at retrieval**, leading agents to unsafe actions. Proposes a guard that **withholds all revoked records**. Does **not** measure wrongful invalidation. |
| **Graphiti issue #1728** (open, filed 2026-08-04) **[summary]** | Wrongful ("collateral") invalidation: in one production graph, 1,616 of ~3,950 facts (41%) were invalidated; a hand audit of 4 found 3 were wrongful. Root causes claimed: invalidation-candidate search lost its scoping to the new edge's endpoints (looks like a regression), and the LLM judgment gets no information about which entities each fact connects. Proposed fix `_could_replace()` in **PR #1729** (status **[verify]**). |
| **Graphiti PR #1940** (open, 2026-09-29; fixes issue #1841) **[summary]** | Missed invalidation: "released/removed from project" statements did not close the prior "assigned to" fact, because end-only facts (only `invalid_at`) were not handled; also keeps same-endpoint facts in the contradiction pool when hybrid search misses them. |
| **Graphiti issue #1865** **[excerpt]** | Temporal edge dedup collapses disjoint occurrences. |
| **Graphiti issue #1920** (~2026-09-25) **[excerpt]** | With local models, `json_object` mode makes models echo the schema back (fails Pydantic validation); `json_schema` mode with Ollama uses grammar-constrained decoding. |

### Verified 2026-10-04 by reading code (graphiti-core 0.30.2 and MemoryAgentBench @ 5380260) **[read]**

**MemoryAgentBench's "Zep/Graphiti 7%" was produced by Zep Cloud, with protocol choices that discard data** (`methods/zep.py`, `agent.py::_handle_zep_agent`, `Structure_rag_gpt-4o-mini-zep.yaml`):
- It uses the hosted **Zep Cloud** API (`zep_cloud` SDK), not open-source Graphiti. Our study tests open-source Graphiti; we must say so.
- Each 4,096-token chunk (~17,400 characters) is sent with `data=content[:9998]`, so **everything after 9,998 characters is silently dropped**. Our simulation with MAB's own chunker (`harness/fc_pairs.py` + inline copy of `chunk_text_into_sentences`): **6K: only 319/455 facts (70%) reach Zep, and for 48/143 pairs (34%) the new fact is never ingested. 32K: 1,339/2,310 facts (58%) ingested, 320/712 pairs (45%) lose the new fact.** Those questions are unanswerable regardless of invalidation.
- No `reference_time` per fact: a whole chunk is one episode, so old and new versions in the same chunk share a time (6K: 30 of the 64 fully ingested pairs are in the same chunk).
- The answering prompt says "the newer fact has larger serial number", but Graphiti stores synthesized fact strings, so serial numbers are gone at answer time.
- Caveat: this is the repo's current code; whether Table 3 was produced by exactly this code is **[verify]**.

**Graphiti invalidation logic (`utils/maintenance/edge_operations.py`)**:
- Duplicate candidates = edges between the **same two nodes**. An FC update ("born in London" -> "born in Leeds") has a **different target node**, so the old edge can only be found through the **invalidation-candidate search**: an **unscoped** BM25 + cosine hybrid search over the whole group, **top 10** (`DEFAULT_SEARCH_LIMIT = 10`, `SearchFilters()` empty). This confirms the scoping claim in issue #1728 for 0.30.2.
- The LLM (`dedupe_edges.resolve_edge`) returns `contradicted_facts`; then `resolve_edge_contradictions` invalidates only if **both** edges have `valid_at` set **and** old `valid_at` < new `valid_at` (strict). Null `valid_at` or equal timestamps means **no invalidation, even if the LLM flagged a contradiction**. End-only facts (only `invalid_at`) never invalidate anything (the PR #1940 bug, still present in 0.30.2).
- `valid_at` comes from the extraction LLM (or the `extract_timestamps` prompt: "If the fact is ongoing (present tense), set valid_at to REFERENCE TIME ... leave both null if no time is stated").
- Node extraction (`prompts/extract_nodes.py::extract_text`) is conservative ("When in doubt, do NOT extract"); edges whose endpoints were not extracted are **dropped** (`extract_edges`, name validation).
- `OpenAIGenericClient` ignores `model_size`, so `small_model` has no effect with local models.

### First pilot evidence (smoke test, 9 facts, qwen3-8b-12k, see RUNLOG.md)
- Without entity types only 1/9 facts became edges (objects not extracted). With 9 entity types (`harness/entity_types.py`), 6/9.
- Both test pairs failed **before** the invalidation step: the new or old object was not extracted, and one edge got a `valid_at` copied from a previous episode.
- **Implication:** with an 8B model, extraction may dominate the failures. The strong-model reference (E5) is essential; consider making a stronger model (Kaggle, free) the main ingestion model.

### The gap
Every existing evaluation scores **end-to-end answers**. **Nobody has measured Graphiti's invalidation step itself**:
- how often it misses updates vs. wrongly invalidates true facts (the second error has only a 4-fact anecdote);
- which pipeline step causes each failure;
- whether MemoryAgentBench's 7% reflects Graphiti or the ingestion protocol (4,096-token chunks: old and new versions of a fact may arrive in the same episode with the same timestamp, while Graphiti orders facts by time, not serial number);
- whether the two open fixes help, and at what cost in the other error.

### Related work to cite and position against (not overlaps of the core claim)
- REAL (arXiv 2606.10694) **[read]**: cardinality-aware temporal updates (single- vs. multi-valued relations) inside a new memory system. Relevant if we propose a structural fix.
- AMU (arXiv 2609.36976) **[summary]**: small-model Duplicate/Update/Separate classification for memory writes.
- MemTrace (arXiv 2605.28732) **[excerpt]**: error taxonomy for memory systems; Mem0 update errors.
- STALE (arXiv 2605.06527): implicit-conflict benchmark. Whether Graphiti was tested is **[verify]** (check its section 4.4).
- MemoryArena, EvoMemBench, MemFail, MEMAUDIT (write-quality oracle, 2605.02199): broader memory evaluation.
- Zep paper (arXiv 2501.13956): Graphiti's design, including invalidation.

---

## 6. Research questions

- **RQ1 (artifact):** Does Graphiti's FC score change when facts are ingested one per episode with increasing timestamps, instead of in MemoryAgentBench's 4,096-token chunks?
- **RQ2 (error rates):** Measured directly in the graph, what are Graphiti's **missed-update rate** and **wrongful-invalidation rate**?
- **RQ3 (where it breaks):** Which pipeline step accounts for each failure: extraction, entity resolution, candidate search, LLM contradiction judgment, or retrieval?
- **RQ4 (fixes):** How do PR #1729, PR #1940, both, and (optionally) our own fix change the two error rates?
- **RQ5 (optional, practical payoff):** If retrieval filters to "currently valid" facts (what the "Revoked" guard does), how many tokens does it save and how much accuracy is lost to wrongful invalidation?

**What the paper should be able to say** (fill X, Y, Z, N, W only from measurements): *"Graphiti misses X% of updates and wrongly invalidates Y% of true facts. Z% of failures come from step N. Under fair ingestion, MemoryAgentBench's 7% becomes W%. Fix A reduces missed updates but raises wrongful invalidations (or not)."*

**What we may not claim:** that results hold for other Graphiti versions, other models without testing, or other benchmarks.

---

## 7. Experimental design

### 7.1 Data
- **Primary:** MemoryAgentBench FactConsolidation, single-hop, **6K context** first (1 context, 100 questions). HuggingFace `ai-hyz/MemoryAgentBench`, MIT license. Code: `github.com/HUST-AI-HYZ/MemoryAgentBench`.
- **Answer key for invalidation:** the HF metadata has **no** pair information, so pairs are reconstructed by `harness/fc_pairs.py` (split each fact at its template connector, group by subject + relation): **6K: 455 facts, 143 old→new pairs; 32K: 2,310 facts, 712 pairs**; no ambiguous groups. 70/100 6K answers equal a new-fact object (the rest need checking: aliases or questions on unpaired facts).
- **Optional realism check:** LongMemEval knowledge-update questions (real conversations with timestamps).
- Larger FC contexts (32K) only if run time allows.

### 7.2 Ingestion protocols (RQ1)
- **P-MAB:** replicate MemoryAgentBench's protocol (4,096-token chunks; replicate its timestamp handling, **[verify]** in its code).
- **P-Fair:** one fact per episode, `reference_time` increasing with serial number.
- Using one fact per episode also makes the answer-key mapping exact: each Graphiti edge lists its source `episodes`, so edge → fact serial → MQuAKE pair.

### 7.3 Models (keep fixed within an experiment)
- **Main ingestion model:** local `qwen3:8b` via Ollama with **thinking disabled**, using `OpenAIGenericClient` with `structured_output_mode="json_schema"` (grammar-constrained). Pilot must confirm format failures are rare.
- **Embedder:** a local Ollama embedding model (e.g. `nomic-embed-text`, **[verify]**), fixed for all runs.
- **Strong-model reference:** one hosted model on the 6K test, to separate Graphiti-design failures from small-model failures. Pick a cheap capable model; estimate cost from pilot tokens and get owner approval first.
- **Answering model for QA accuracy:** local, fixed. Use MemoryAgentBench's own scoring metric (**[verify]** exact metric in its code).

### 7.4 Configurations (RQ4)
| Config | Description |
|---|---|
| C0 | Stock Graphiti at a pinned version |
| C1 | C0 + PR #1729 (scoped invalidation candidates) |
| C2 | C0 + PR #1940 (end-only negations, same-endpoint candidates) |
| C3 | C0 + both |
| C4 (optional) | Our own fix, designed from the RQ3 results |

Run each key configuration **3 times** (LLM extraction is not fully deterministic) and report spread.

### 7.5 Experiment list
| ID | What | Answers |
|---|---|---|
| E0 | Pilot: C0, P-Fair, 6K, qwen3:8b | Run time, format-failure rate, sanity of metrics |
| E1 | C0 under P-MAB vs. P-Fair | RQ1 |
| E2 | Error rates from the graph state for C0 | RQ2 |
| E3 | Step attribution of every miss and wrongful invalidation | RQ3 |
| E4 | C1, C2, C3 (and C4) vs. C0 | RQ4 |
| E5 | Strong-model reference run (C0, P-Fair, 6K) | Design vs. model-size confound |
| E6 (optional) | Valid-only retrieval vs. all facts vs. all facts with dates | RQ5 |
| E7 (optional) | Mem0 as a second system; LongMemEval knowledge-update check | Generality |

---

## 8. Metrics and statistics

Let **S** = the set of old facts that have a newer conflicting version in the context (from the answer key), and **N** = the facts with no newer version.

- **Missed-update rate** = old facts in S whose edge is still valid at the end ÷ facts in S that were extracted. Count extraction failures separately.
- **Wrongful-invalidation rate** = facts in N whose edge was invalidated ÷ facts in N that were extracted.
- **Invalidation precision** = correct invalidations ÷ all invalidations.
- **Step attribution** for each miss: (a) not extracted, (b) entity not merged with the existing node, (c) old edge never in the contradiction-candidate pool, (d) candidate present but LLM said "no contradiction", (e) invalidated but still returned by retrieval. For each wrongful invalidation, record which candidate search and LLM decision caused it.
- **QA accuracy** on the 100 questions, with MemoryAgentBench's metric.
- **Reliability:** schema-validation failures, retries, dropped episodes.
- **Cost:** tokens per run and wall-clock time.

**Statistics:** bootstrap confidence intervals over fact pairs; paired tests (e.g. McNemar) on per-pair outcomes between configurations; report spread across the 3 repeats. Only one 6K context is used, so state that limitation and add 32K or LongMemEval if time allows.

---

## 9. Implementation plan (ordered checklist)

1. **Environment.** Owner installs Docker. Create a `uv` venv; `pip install "graphiti-core[falkordb]"` at a pinned version; start FalkorDB (`docker run -p 6379:6379 -p 3000:3000 --rm falkordb/falkordb:latest`, pin the tag); `ollama pull qwen3:8b` plus the embedding model; set telemetry off; record all versions in `RUNLOG.md`.
2. **Map the pipeline.** Read the pinned Graphiti source (`graphiti_core/utils/maintenance/edge_operations.py`, node operations, prompts). Produce a table: step → function → prompt → output schema → where invalidation candidates are chosen. Confirm the claims in issue #1728 and PR #1940 against the code.
3. **Logging wrapper.** Wrap the LLM client so every call writes JSONL: run id, config, episode index, step/prompt name, model, prompt and completion tokens, latency, retries, schema-valid?, raw output (truncated), parsed decision.
4. **Data loader and answer key.** Load FC-SH 6K, split it into facts with serial numbers, build the old→new pair map (S and N).
5. **Pilot (E0).** One full build + scoring. Measure run time and format failures. Go/no-go per section 10.
6. **Main experiments (E1-E5).** Apply PRs #1729 and #1940 as patches on the pinned version (record the exact commits).
7. **Analysis.** Notebook producing the tables and figures in section 8; raw JSONL and CSVs saved per run.
8. **Optional extensions (E6, E7, own fix C4).**

Folder layout: `configs/`, `harness/`, `results/<run_id>/`, `analysis/`, `RUNLOG.md` (what was run, versions, cost).

---

## 10. Pilot decision table

| Pilot result | Decision |
|---|---|
| Format failures rare, graph and metrics look sane | Go: run E1-E5 locally with qwen3:8b |
| Frequent format failures even in `json_schema` mode | Try other Ollama settings or a different local model; else move ingestion to Kaggle (free) or a cheap hosted model on the 6K test, after an owner-approved estimate |
| Run time far beyond a few hours per build | Shrink the test (fewer facts), or move to Kaggle |
| 8B makes so many judgment errors that results are dominated by model quality | Lean on E5 (strong-model reference) and the step attribution; consider Kaggle with a 14B+ model as the main model |

---

## 11. Effort estimate (research phase only, part-time alongside classes)

| Phase | Rough effort |
|---|---|
| Setup | 1-2 days |
| Understand Graphiti's pipeline + logging | 2-4 days |
| Answer-key mapping | 2-3 days |
| Pilot | 2-3 days |
| Main experiments (mostly overnight machine time) | 1-2 weeks |
| Failure analysis, tables, figures | 3-5 days |
| **Core total** | **about 4-6 weeks** |
| Extras: own fix (+1-2 wk), Mem0 (+1-2 wk), LongMemEval (+1 wk) | **about 8-10 weeks with all extras** |

The biggest unknown is local run time; the pilot (about 1-1.5 weeks in) replaces these guesses with real numbers. Paper writing is not included.

---

## 12. Honest assessment

- **Type:** a diagnostic measurement study, plus evaluation of fixes. Not a new method unless C4 works.
- **Why it is not a casual paper:** it requires reading and instrumenting a real codebase, exact metrics from a known answer key (no LLM judge for the core numbers), questioning a published result, controlled experiments, and testing real fixes.
- **Likely reviewer objections and answers:**
  - "Errors come from your small model": E5 strong-model reference + step attribution.
  - "Synthetic one-line facts": LongMemEval knowledge-update check (E7).
  - "Only one system": add Mem0 (E7) to generalize to LLM-managed memories.
  - "Only one 6K context": add 32K if time allows; bootstrap CIs; state the limitation.
- **What raises the level toward Findings:** Mem0 as a second system, our own fix that clearly works, the realism check, careful statistics.
- **What earns extra respect:** released code and data; reporting results to Graphiti's maintainers (ideally a merged PR or acknowledgement).
- **Timing risk:** this area moved fast in 2026 ("Revoked" was posted Sep 8; PR #1940 was opened Sep 29). Start soon. If the PRs get merged mid-project, compare pinned old vs. new versions; that still fits the story.

---

## 13. Open items

- [x] Owner installed Docker (2026-10-04). Still to do: add an API key to `.env` when needed and set a $10 hard limit.
- [ ] Final novelty check on Google Scholar / Semantic Scholar for this exact idea (re-check before submission).
- [x] Pinned graphiti-core 0.30.2 (`requirements.lock`). In 0.30.2 the invalidation search is still unscoped and end-only facts still never invalidate, so neither fix is in. PR merge status still **[verify]** on GitHub.
- [x] No pairs in the metadata; reconstructed from fact templates (`harness/fc_pairs.py`).
- [x] Chunking/timestamps confirmed (section 5, 'Verified'). Still to do: confirm the QA metric in its code.
- [x] Works: 0 parse failures in 62 smoke-test calls, with `reasoning_effort='none'` to disable thinking.
- [x] Local embedding model: nomic-embed-text. Still to do: choose the strong-model reference / decide whether a stronger model (Kaggle) becomes the main ingestion model, given the extraction failures with 8B.
- [ ] Check whether STALE (2605.06527, section 4.4) tested Graphiti.
- [ ] Venue and deadlines (look for agent-memory / LLM-evaluation workshops).
- [ ] Faculty mentor / arXiv endorser.

---

## 14. Backup and follow-up ideas (novelty-checked 2026-10-04, not exhaustive)

**Still open (no paper found):**
1. **Memory erasure attacks:** benign-looking messages that make Mem0 delete, or Graphiti invalidate, true memories. Existing attack papers only inject false memories (MemPoison, GhostWriter 2607.06595, MemoryGraft, sleeper poisoning). Natural follow-up on this project's code.
2. **Memory placement vs. prompt cache:** memory inserted early in the prompt breaks prompt caching (GitHub issues: hermes-agent #25971, open-webui #30239, opencode-agent-memory #8; Zep blog). Nobody has measured the accuracy cost of cache-friendly placement. AgentKVShift / InferScale solve it at the serving layer instead.
3. **GEPA vs. a bigger model** per memory-pipeline step on small local models (closest: MemPro 2606.00619, QA-level only).
4. **Ripple effects** (RippleEdits) on memory systems; partly overlaps MemoryAgentBench FC multi-hop, so weaker.

**Already published, do not propose as novel:** ontology/cardinality update rules (REAL 2606.10694); GraphRAG on changing corpora (TG-RAG 2510.13590); what agents choose to write (MEMAUDIT 2605.02199); agent-code survival; agent PR tests (MSR 2026 Mining Challenge); CLAUDE.md/AGENTS.md staleness; agent dependency vulnerabilities; Agent Skills security; prompt caching in agents (2601.06007); LLM-JEPA (audited with null results, 2605.15394); context-window compaction with graphs (ReCAP 2609.40118 and others).

---

## 15. Starter prompt for a new Claude Code session

> Read `PROJECT_CONTEXT.md` fully. We are doing the Graphiti missed/wrongful-invalidation study. Follow sections 3 and 9. First: (1) check that Docker works and set up the environment with pinned versions and telemetry off, (2) read the pinned Graphiti source and produce the pipeline table from section 9 step 2, confirming or refuting the claims in issue #1728 and PR #1940, and (3) check the MemoryAgentBench FC data for machine-readable old→new pairs. Do not start any run that costs money without a token and dollar estimate and my approval.

---

## 16. Sources

- MemoryAgentBench paper: https://arxiv.org/pdf/2507.05257 · data: https://huggingface.co/datasets/ai-hyz/MemoryAgentBench · code: https://github.com/HUST-AI-HYZ/MemoryAgentBench
- Don't Ask the LLM to Track Freshness: https://arxiv.org/abs/2606.01435
- Control-Plane Placement Shapes Forgetting (FORGETEVAL): https://arxiv.org/abs/2606.15903
- Revoked but Still Authoritative: https://arxiv.org/abs/2609.08258
- Graphiti: https://github.com/getzep/graphiti · issue #1728: https://github.com/getzep/graphiti/issues/1728 · PR #1940: https://github.com/getzep/graphiti/pull/1940 · issue #1865: https://github.com/getzep/graphiti/issues/1865 · issue #1920: https://github.com/getzep/graphiti/issues/1920
- Zep paper: https://arxiv.org/abs/2501.13956
- REAL: https://arxiv.org/abs/2606.10694 · AMU: https://arxiv.org/abs/2609.36976 · MemTrace: https://arxiv.org/abs/2605.28732 · STALE: https://arxiv.org/abs/2605.06527 · MEMAUDIT: https://arxiv.org/abs/2605.02199
- TG-RAG: https://arxiv.org/abs/2510.13590 · MemPro: https://arxiv.org/abs/2606.00619 · GEPA: https://arxiv.org/abs/2507.19457
- Memory attacks: MemPoison https://arxiv.org/abs/2605.29960 · GhostWriter https://arxiv.org/abs/2607.06595 · MemoryGraft https://arxiv.org/abs/2512.16962
- Prompt cache: hermes-agent issue https://github.com/NousResearch/hermes-agent/issues/25971 · Zep blog https://blog.getzep.com/where-you-put-memory-in-the-prompt-can-cut-your-token-bill-up-to-2x/ · Don't Break the Cache https://arxiv.org/abs/2601.06007
