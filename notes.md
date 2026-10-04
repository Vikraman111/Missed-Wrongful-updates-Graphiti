# Research notes

Running log of findings, organized by where they will go in the paper. Every entry says how we know it: **[measured]** (our runs, with the run folder), **[code]** (read in source, with file and version), **[paper]** (from a published paper), **[issue]** (GitHub issue or PR). Unverified items are marked **[verify]**. Newest entries go at the bottom of each section.

---

## 1. Motivation / the paradox (Introduction)
- Graphiti scores 7.0% on MemoryAgentBench FactConsolidation single-hop (FC-SH); BM25 scores 48%. **[paper]** MemoryAgentBench, arXiv 2507.05257, Table 3.
- FORGETEVAL: Graphiti 17/242 = 7.0% on evaluable forgetting cases. **[paper]** arXiv 2606.15903, Table 13.
- "Revoked but Still Authoritative": Graphiti recorded the revocation in only 4/9 scenarios and returns revoked facts by default. **[paper]** arXiv 2609.08258.
- Wrongful invalidation reported in production: 41% of ~3,950 facts invalidated, 3 of 4 audited were wrongful. **[issue]** getzep/graphiti #1728 (anecdote, n=4).

## 2. How the 7% was produced (RQ1: is it real?)
- MemoryAgentBench evaluated **Zep Cloud** (`zep_cloud` SDK), not open-source Graphiti. **[code]** external/MemoryAgentBench @ 5380260, `methods/zep.py`, `agent.py::_handle_zep_agent`.
- Chunks of 4,096 tokens (~17,400 chars) are truncated with `data=content[:9998]`. **[code]** same.
- Simulation with MAB's own chunker: 6K, 319/455 facts (70%) reach Zep, and 48/143 pairs (34%) lose the new fact; 32K, 1,339/2,310 facts (58%), 320/712 pairs (45%) lose the new fact. **[measured]** inline simulation, 2026-10-04 (reproduce: chunk with `chunk_text_into_sentences(ctx, 4096)`, wrap in the FC memorize template, cut at 9,998 chars).
- No per-fact time: one chunk = one episode, so pairs in the same chunk share a timestamp (6K: 30 of the 64 fully ingested pairs). **[measured]** same simulation.
- The answer prompt tells the model "newer fact has larger serial number", but Graphiti stores synthesized fact strings without serials. **[code]** `utils/templates.py` (factconsolidation query) + Graphiti `extract_edges`.
- **[verify]** whether this exact code produced the published Table 3.

## 3. How Graphiti decides to invalidate (Method background)
All **[code]** graphiti-core 0.30.2, `graphiti_core/utils/maintenance/edge_operations.py` unless stated.
- Duplicate candidates = existing edges between the same two nodes (`get_between_nodes`). An FC update has a different target node, so the old edge is reachable only through the invalidation-candidate search.
- Invalidation candidates = hybrid BM25 + cosine search over the **whole group**, no filter, top 10 (`SearchFilters()`, `DEFAULT_SEARCH_LIMIT = 10` in `search/search_config.py`). Matches issue #1728's scoping claim.
- LLM step `dedupe_edges.resolve_edge` returns `duplicate_facts` and `contradicted_facts`.
- `resolve_edge_contradictions` invalidates an old edge only if both edges have `valid_at` and old `valid_at` < new `valid_at` (strict). Null or equal timestamps mean no invalidation even when the LLM flags a contradiction.
- End-only facts (only `invalid_at`) never invalidate others (the PR #1940 bug; still present in 0.30.2).
- Edges whose endpoints were not extracted as nodes are dropped (`extract_edges`, name validation).
- Node extraction prompt is conservative: "When in doubt, do NOT extract." **[code]** `prompts/extract_nodes.py::extract_text`.
- `OpenAIGenericClient` ignores `model_size`, so `small_model` has no effect with local models. **[code]** `llm_client/openai_generic_client.py`.

## 4. Data and answer key (Experimental setup)
- FC-SH 6K: 455 numbered facts, 100 questions; 32K: 2,310 facts. HF `ai-hyz/MemoryAgentBench`, `Conflict_Resolution` parquet. **[measured]**
- No pair metadata; pairs reconstructed from templates: 6K 143 pairs, 32K 712 pairs, no ambiguous groups. **[measured]** `harness/fc_pairs.py`.

## 5. Pilot results
- Smoke test, 9 facts (pairs 0→306, 3→36), qwen3-8b-12k, one fact per episode: **[measured]** RUNLOG.md, results/smoke_*
  - No entity types: 1/9 facts became edges; the extractor dropped objects (London, Fatah, wide receiver).
  - With 9 entity types: 6/9 edges; 0 JSON failures in 32 calls; ~8 s per fact.
  - Both pairs failed before invalidation: an object was not extracted; one edge took `valid_at` from a previous episode instead of its own reference time.

## 6. Engineering notes (Reproducibility appendix)
- FalkorDB `latest` (6.0.1) breaks graphiti-core 0.30.2 (`db.idx.fulltext.createNodeIndex` signature). Use v4.22.0.
- Ollama default context was 4,096 tokens; Graphiti prompts reach ~1,700 tokens in the smoke test, but longer later. Use num_ctx 12288.
- Qwen3 thinking: `reasoning_effort: "none"` disables it on Ollama's OpenAI endpoint; `think: false` does not.

## 7. Limitations to state
- We test open-source Graphiti, while MemoryAgentBench tested Zep Cloud.
- Synthetic one-line facts; a single 6K context unless extended.
- Local 8B model: extraction weaknesses may dominate (needs the strong-model reference).

## 5b. Pilot: first 40 facts, qwen3-8b-12k, entity types, P-Fair (results/test40_8b) **[measured]**
- 40 facts → 32 edges (extraction rate 0.80); 0 JSON failures in 156 LLM calls; 0 episode errors.
- 2 pairs in range (3→36 Hines Ward, 16→34 Chanel): both caught (old edge invalidated at the new fact's time).
  - Note: pair 3→36 was missed at extraction in the 9-fact smoke test but caught here, so outcomes vary between runs (nondeterminism / different context). Repeats are needed.
- **1 wrongful invalidation reproduced:** "Robert A. Heinlein is a citizen of United States of America" (fact 22) invalidated at minute 27 by "The author of Starship Troopers is Robert A. Heinlein": same entity, unrelated relation. This is the collateral pattern of issue #1728.
- Unscoped candidates: the same unrelated facts (e.g. Heinlein's citizenship, Bengaluru–Asia, BBC director) appear in almost every resolve_edge candidate list, because the top-10 hybrid search ranks broadly similar sentences over the whole graph.
- 31/32 edges got valid_at = their own reference time; 1 got another time.
- Speed: ~8–10 s per fact when not suspended.

## 5c. Runaway generation (engineering + possible finding) **[measured]**
- First baseline attempt: one `extract_nodes.extract_text` call produced 16,384 tokens of `"episode_indices": [0, 1, 2, ...]` (570 s, finish_reason=length, invalid JSON). With Graphiti's 4 retries at temperature 0 this would stall one fact ~40 min. Small models under constrained decoding can loop inside arrays; Graphiti's schema field `episode_indices` invites it even for single-episode extraction. Guard: decision D11.

## 5d. Answer pipeline check (results/test40_8b/answers, 5 questions) **[measured]**
- Works end to end. When a fact is missing from the graph the answering model falls back on real-world knowledge (e.g. "France" for where rugby union was created; the counterfactual answer is "India"), which hurts on FactConsolidation's counterfactual facts. Expect this to matter when interpreting accuracy.
- Fact 63 ("The univeristy where Joan Didion was educated is University of California, Berkeley.") loops deterministically: 4 attempts × 2,048 tokens (temperature 0 then 0.4), ~290 s, then the episode fails with JSONDecodeError and the fact is lost. The guard keeps the run moving. Count such episode errors per run as "lost to generation failure". **[measured]** results/pilot_8b_6k/episodes.jsonl

## 5e. MID-RUN baseline (pilot_8b_6k, first 332/455 facts, scored 2026-10-04 ~14:00) **[measured, interim, not final]**
Answer key v2 (162 pairs in 6K; see 4b). qwen3-8b-12k, entity types, P-Fair.
- Extraction: 243/332 facts became edges (73%). 29 of 83 in-range pairs lost at least one side to extraction.
- Pairs with both sides extracted (54): **caught by the right fact 46**, caught by an unrelated fact 6, **missed 2** (both `llm_no_flag`). Missed-update rate 3.7%.
- **Wrongful invalidation: 59 of 176 facts that should stay valid were invalidated (33.5%)**, including 26 *new* facts (the update itself later killed). Killers: 32 share an entity with the victim (issue #1728 pattern), **27 share no entity at all** (e.g. "Kylie Minogue speaks German" killed "William Waynflete speaks English"; "The official language of USA is German" killed "United Kingdom is located in Europe").
- Mechanism (from code): candidates come from an unscoped top-10 search; whatever the LLM lists in `contradicted_facts` is invalidated as long as old valid_at < new valid_at, which is always true under P-Fair. Nothing checks that the two facts share an entity (this is what PR #1729's `_could_replace` adds).
- **This reverses our working hypothesis:** under fair ingestion with an 8B model, Graphiti's dominant error is *forgetting too much* (≈1/3 of valid facts), not missing updates (≈4%). Consistent with issue #1728's production report (41% of facts invalidated). Must test whether a stronger model flags fewer false contradictions (Kaggle).

## 4b. Answer key v2 (2026-10-04)
- v1 split each fact at its last connector, which fails when the object contains a connector ("University **of** Southern California", "Baron Hall **of** Birkenhead"). v2 considers every connector occurrence and keeps the longest prefix shared by exactly two facts (mutual). 6K: 143 → 162 pairs; 32K: 712 → 839; none removed. Answers matching a new-fact object: 70 → 79 (6K). The MAB truncation simulation numbers in section 2 used v1 pairs and must be recomputed.

## 5f. FINAL baseline: pilot_8b_6k (all 455 facts, P-Fair, qwen3-8b-12k, entity types, laptop RTX 5050) **[measured]**
Build 73.5 min; 1,617 LLM calls, 9 parse failures, 1 episode lost (fact 63, deterministic runaway).
- **Extraction:** 328/455 facts became edges (72.1%).
- **Updates (162 pairs):** 62 pairs lost a side to extraction (neither 28, old 13, new 21). Of the 100 with both sides: **caught by the right fact 77**, caught by an unrelated fact 22, **missed 1** → missed-update rate **1%**.
- **Wrongful invalidation: 78 of 207 facts that should stay valid (37.7%)**; includes **45 new facts** (the update itself later killed). Killers: 40 share an entity with the victim, **38 share none**.
- **QA accuracy (MAB substring EM, 100 questions, local 8B answerer): 67% with default retrieval; 61% when invalidated facts are filtered out (valid_only).** Published MemoryAgentBench score for Zep: 7.0%.
  - Filtering by validity *lowers* accuracy by 6 points: wrongly invalidated true facts are removed from context (RQ5 evidence; contrast with the "Revoked" paper's guard).
- Caveats: single run; open-source Graphiti vs Zep Cloud; local 8B answerer vs gpt-4o-mini; no same-answerer baselines yet (BM25 / full context) → add them (cheap, answer-only).

## 2b. MAB truncation simulation, recomputed with answer key v2 **[measured]**
- 6K: 319/455 facts (70%) reach Zep; of 162 pairs, the new fact never reaches Zep for 52 (32%), the old fact for 47; both reach it for 76, of which 36 sit in the same chunk (same timestamp). **19/100 questions have an answer fact that never reached Zep** (answer-string matching, approximate).
- 32K: 1,339/2,310 (58%); of 839 pairs, new lost 377 (45%); both kept 292 (31 same chunk); 9/100 questions' answer facts never reached Zep.
- Supersedes the v1 numbers in section 2 (48/143 pairs → 52/162 pairs for 6K).

## 5g. Kaggle smoke test (graphiti-smoke v4, 2× T4) **[measured]**
- Setup 2.7 min (FalkorDB bundle, Ollama 0.34.4 on 2 GPUs, models, uv venv). Model digest qwen3-8b-12k = 1fd41e76a282, identical to the laptop. qwen3-14b-12k = fd11009cb9e9 (from qwen3:14b bdbd181c33f2).
- First 15 facts: 8B extracted 13/15 (87%), **14B extracted 15/15**; 0 parse failures (58 and 59 calls), 0 episode errors.
- Speed on T4: 8B ~14.6 s/fact (laptop RTX 5050: ~9–10 s), 14B ~25.7 s/fact; first fact includes model load (~2 min).

## 5h. Truncation ablation: abl_kept_8b_6k (only the 319 facts that survive MAB's 9,998-char cut; own timestamps) **[measured]**
Build 53.5 min; 1 episode lost to a runaway loop.
- **QA accuracy 51% (default) / 51% (valid_only), vs 67% / 61% for the full baseline → truncation alone costs ~16 points.** Expected from the simulation: 19/100 questions' answer facts never reach the store. Question-level: 23 right→wrong, 7 wrong→right (run-to-run variance plus a smaller graph).
- Extraction 72.4% (same as baseline). 76 pairs fully ingested by MAB: 37 caught by the right fact, 9 by another fact, **0 missed**; 30 lost a side to extraction.
- Wrongful invalidation 52/173 = 30.1% (baseline 37.7%; smaller graph → fewer candidates). Killers: 27 share an entity, 25 share none.

## 5i. Truncation + shared timestamps: abl_kepttime_8b_6k (319 MAB-surviving facts; all facts of one MAB chunk share one reference time) **[measured]**
Build 46.9 min; 0 episode errors.
- **Missed updates jump from 0% to 27.7%** (13 of 47 pairs with both sides extracted), all attributed to `timestamp_rule`.
- **Mechanism shown directly:** of the 25 fully extracted pairs whose old and new facts are in the same MAB chunk: truncation-only run (own timestamps) → 22 caught by the right fact, 3 by another fact; shared-timestamp run → **0 caught by the right fact**, 13 missed (LLM flagged the contradiction but old valid_at == new valid_at fails the strict `<` test), 12 closed later by a fact from the next chunk (wrong reason). Pairs in different chunks behave as before (22 caught, 0 missed).
- Wrongful invalidation drops to 19.1% (33/173): the same strict-time rule also blocks wrongful invalidations within a chunk. (Killer attribution is ambiguous here because many facts share each time.)
- **QA accuracy 51% (default) / 47% (valid_only)**: no further drop vs truncation-only (51%/51%) with the 8B answerer. With equal timestamps both versions show the same date range in the context, so the answerer cannot use dates to pick the newer one; aggregate accuracy unchanged in this run (single run, variance unknown).

## 6b. Decomposition so far (8B, FC-SH 6K, local)
| Run | QA (all) | QA (valid_only) | Missed updates | Wrongful |
|---|---|---|---|---|
| Fair protocol, all facts | 67% | 61% | 1% | 37.7% |
| + MAB truncation (319 facts) | 51% | 51% | 0% | 30.1% |
| + shared chunk timestamps | 51% | 47% | 27.7% | 19.1% |
| MAB published (Zep Cloud) | 7% | — | — | — |
Remaining gap (51% → 7%) is not explained by truncation or timestamps alone with this setup. Candidates: whole-chunk extraction (~150 facts per LLM call), Zep Cloud vs open-source Graphiti, answer model, retrieval details. Next: replicate MAB's chunked episodes exactly.

## 5j. Same-answerer reference points, 8B answerer (results/answer_baselines_8b) **[measured]**
- **Full context (all 455 numbered facts in the prompt, MAB long-context query): 30%.**
- **Fact-level BM25 top-10 (serials kept, MAB RAG query): 56%.**
- Graphiti (fair protocol, same answerer): 67% → beats both same-answerer baselines on FC-SH 6K. (MAB published, gpt-4o-mini answerer: BM25 48%, Zep 7%.) The 8B model cannot do serial-number conflict resolution over 455 facts in context (30%), which is why retrieval-based methods win here.

## 3b. Graphiti ingestion pipeline, step by step (graphiti-core 0.30.2, `Graphiti.add_episode`) **[code + measured]**
1. **Context:** last `EPISODE_WINDOW_LEN = 3` episodes before the reference time are fetched as context.
2. **Entity extraction (LLM, `extract_nodes.extract_text`):** names + types; conservative prompt ("When in doubt, do NOT extract").
3. **Entity resolution:** exact-name collapse → cosine search over existing nodes → deterministic similarity heuristics → LLM (`dedupe_nodes.nodes`) for ambiguous cases; merge or create.
4. **Fact extraction (LLM, `extract_edges.edge`):** source, target, relation, fact sentence, valid_at/invalid_at; edges whose endpoints were not extracted in step 2 are dropped.
5. **Fact resolution (per new edge):** (a) exact-duplicate fast path; (b) duplicate candidates = existing edges between the same two nodes; (c) invalidation candidates = hybrid BM25+cosine search over the whole group, top 10, unfiltered; (d) LLM `dedupe_edges.resolve_edge` returns `duplicate_facts` and `contradicted_facts`; (e) timestamps via `extract_edges.extract_timestamps` if missing; (f) `resolve_edge_contradictions`: old.invalid_at = new.valid_at iff both valid_at set and old < new (strict); a newer contradicted candidate instead expires the new edge. Candidates come only from the database, so **edges extracted from the same episode are never compared with each other**.
6. **Entity summaries (LLM, `extract_nodes.extract_summaries_batch`).**
7. **Save:** episode, nodes, edges (+embeddings), MENTIONED_IN links; invalidated edges get invalid_at/expired_at (nothing deleted).
8. **Search:** hybrid BM25 + cosine over edges/nodes/episodes, RRF; invalidated edges are returned unless filtered.
- Cost: 1,617 LLM calls for 455 facts (~3.6 per fact) in pilot_8b_6k.
- Failure map: steps 2+4 → extraction loss (28%); 5c+5d+5f → wrongful invalidation (38%, no shared-entity check; PR #1729 adds one); 5f strict-time rule → missed updates under shared timestamps (28%); 5 same-episode blindness → updates inside one chunk impossible (MAB chunk protocol); 8 → valid-only filtering costs 6 points.

## 5k. Exact MAB protocol replication: mabchunk_8b_6k (2 truncated chunks of 9,998 chars as single episodes, chunk i at BASE+i min, MAX_OUTPUT_TOKENS 9000) **[measured]**
Build 21.5 min (chunk 0: 172 facts, 724 s; chunk 1: 147 facts, 569 s); 105 LLM calls; 1 parse failure (first edge-extraction attempt hit the 9,000-token cap; retry succeeded with a shorter list).
- **Extraction collapses: 128/319 facts (40.1%)** vs 72% with one fact per episode.
- **Updates: only 8 pairs have both sides extracted; 0 caught by the right fact, 1 by another fact, 7 missed (87.5%)** (4 LLM did not flag, 2 timestamp rule, 1 no candidates). Same-chunk pairs can only be compared if both edges reach the DB in different episodes; within one episode they are never compared (step 5 of 3b).
- Wrongful invalidation 14/98 (14.3%): fewer comparisons happen at all.
- **QA accuracy 38% (default) / 36% (valid_only).** Below same-answerer BM25 (56%), whereas under the fair protocol Graphiti (67%) is above it → **the ranking flips with the ingestion protocol**, reproducing MAB's qualitative result (Zep < BM25) with open-source Graphiti.
- Context per question is ~21K chars because episode search returns the raw 10K-char chunks (MAB's template includes episodes), so part of the 38% likely comes from raw chunk text rather than the graph.
- Still above the published 7%: the remaining gap may come from Zep Cloud itself (not replicable without an account), the gpt-4o-mini answerer, or other Zep-side processing; we cannot attribute it further. State as a limitation.

## 6c. Decomposition table, updated (8B, FC-SH 6K, local)
| Protocol | Extraction | Missed updates | Wrongful | QA all | QA valid_only |
|---|---|---|---|---|---|
| Fair: one fact per episode, own times | 72% | 1% | 37.7% | 67% | 61% |
| + MAB truncation | 72% | 0% | 30.1% | 51% | 51% |
| + shared chunk times | 72% | 27.7% | 19.1% | 51% | 47% |
| Exact MAB: whole truncated chunks as episodes | 40% | 87.5% (7/8) | 14.3% | 38% | 36% |
| Same-answerer BM25 / full context | — | — | — | 56% / 30% | — |
| MAB published (Zep Cloud, gpt-4o-mini) | — | — | — | 7% | — |

## 5l. Baseline repeat: pilot_8b_6k_r2 (same config as pilot_8b_6k; resumed at fact 109 after the Ollama hang, D22) **[measured]**
| | run 1 | run 2 |
|---|---|---|
| Extraction | 72.1% | 72.5% |
| Caught (right fact) / by other / missed | 77 / 22 / 1 | 75 / 22 / 3 |
| Missed-update rate (both extracted) | 1.0% | 3.0% |
| Wrongful invalidation | 78/207 = 37.7% | 75/206 = 36.4% |
| New facts wrongly invalidated | 45 | 43 |
| Killers sharing an entity / none | 40 / 38 | 37 / 38 |
| QA all / valid_only | 67% / 61% | 65% / 58% |
- Question-level agreement between runs: 86/100. **The headline findings are stable across repeats** (wrongful ≈ 37%, missed ≈ 1–3%, QA 65–67%, valid_only filter costs 6–7 points).

## 5m. Kaggle batch 1 (graphiti-batch1 v2, 2× T4, all 7 jobs done in 310 min, no hangs) **[measured]**
| Run | Extraction | Caught (right) | Caught (other) | Missed | Wrongful | New facts killed | QA all | QA valid_only |
|---|---|---|---|---|---|---|---|---|
| 8B baseline (laptop r1) | 72% | 77 | 22 | 1 | 78/207 = 38% | 45 | 67% | 61% |
| 8B baseline (laptop r2) | 73% | 75 | 22 | 3 | 75/206 = 36% | 43 | 65% | 58% |
| 8B baseline (Kaggle) | 73% | 75 | 25 | 0 | 73/210 = 35% | 45 | 71% | 66% |
| **14B baseline (Kaggle)** | **88%** | 95 | 28 | 10 | **69/259 = 27%** | 42 | **84%** | 78% |
| **8B + PR #1729** | 73% | 71 | 2 | **29** | **2/212 = 1%** | 2 | 62% | 62% |
| 8B + PR #1940 | 73% | 74 | 21 | 4 | 63/209 = 30% | 33 | 68% | 58% |
| 8B + both | 74% | 75 | 2 | 24 | 1/209 = 0% | 0 | 67% | 62% |
Same-answerer baselines: 8B BM25 55–56%, full context 30%; **14B BM25 74%, full context 37%**.

**Findings**
1. **Wrongful invalidation is not just a small-model artifact:** 14B still wrongly invalidates 27% of facts that should stay valid (69/259; 40 share an entity, 29 share none), vs ~36% for 8B. Bigger model = fewer, not zero. 14B extracts far more (88% vs 73%), catches more updates (95), and scores 84% QA (vs BM25 74% with the same answerer).
2. **PR #1729 eliminates wrongful invalidation (35% → 1%) but creates missed updates (0 → 29 of 102, 28%)**; QA drops to 62% (Kaggle 8B baseline 71%). Cause (inspected all 23 `missed:other`): its `_could_replace` requires the same relation name after case/separator folding, but the LLM names relations inconsistently (`LOCATED_IN` vs `IS_LOCATED_IN`, `CITIZEN_OF` vs `IS_CITIZEN_OF`, `CREATED_IN` vs `WAS_CREATED_IN`, `DIRECTOR_OF` vs `DIRECTS`: 16 cases), and extraction direction flips (`Sapkowski -AUTHOR_OF-> The Witcher` vs `The Witcher -AUTHOR_OF-> T. S. Eliot`: 5 cases; shared node in the opposite position is rejected by design).
3. **PR #1940** has little effect on this data (wrongful 35% → 30%, missed 0 → 4); expected, since FC updates are positive replacements with different targets, not "removed from" negations or same-endpoint facts.
4. **Both PRs together** ≈ PR #1729 (wrongful 0%, missed 24%).
5. Run-to-run variance of the 8B baseline across 3 runs (2 laptop, 1 Kaggle T4): wrongful 35–38%, missed 0–3%, QA 65–71%.

**Implication for our own fix:** keep #1729's structural guard (shared entity) but make the relation test tolerant: normalize relation names (strip IS_/WAS_/HAS_ etc., compare stems or embedding similarity) and allow the shared entity in either position when the relation matches. Target: recover most of the 29 misses while keeping wrongful invalidation near #1729's ~1%.

## 5n. Our fix, interim (ours_8b_6k at 186/455 facts, 21:29 IST) **[measured, interim]**
- 24 pairs in range: **17 caught by the right fact, 0 missed**, 7 lost to extraction.
- **Wrongful invalidation 2/120 (1.7%)**, both killers share an entity. (Full-run references: baseline 35–38% wrongful / 0–3% missed; PR #1729 1% wrongful / 28% missed.)
- Decision: launched Kaggle batch2 (graphiti-batch2) at 21:30 IST.

## 5o. Our fix, FINAL (ours_8b_6k: 455 facts, fair protocol, qwen3-8b-12k, laptop; patch ours_src.diff) **[measured]**
| Setup (8B) | Caught (right fact) | Caught (other) | Missed | Wrongful | New facts killed | QA all | QA valid_only |
|---|---|---|---|---|---|---|---|
| Graphiti as-is (3 runs) | 75–77 | 22–25 | 0–3% | 34.8–37.7% | 43–45 | 65–71% | 58–66% |
| PR #1729 | 71 | 2 | 28% (29/102) | 0.9% | 2 | 62% | 62% |
| PR #1729 + #1940 | 75 | 2 | 24% | 0.5% | 0 | 67% | 62% |
| **Our fix** | **91** | **1** | **6% (6/98)** | **2.5% (5/204)** | **3** | **71%** | **65%** |
- Our fix keeps wrongful invalidation near PR #1729's level (2.5% vs 0.9%; baseline ~36%) while missing far fewer updates (6% vs 28%), and catches the most updates *for the right reason* of any setup (91/98 = 93%). QA ties the best baseline run (71%); QA differences are within the ±9-point interval of 100 questions, so the graph-level metrics are the main evidence.
- **Remaining misses (5 blocked by the filter):** 4 are extraction errors where the new edge has the wrong subject (e.g. "Boeing -CEO-> …" for a Ford Motor Company fact), so no structural rule could match them; 1 is a relation synonym with no shared token (ORIGINATED_IN vs WAS_CREATED_IN).
- **Remaining wrongful kills (5):** 2 share only the object with the same relation (UK -LOCATED_IN-> Europe killed by London -LOCATED_IN-> Europe: many subjects share one object); 3 come from the direction tolerance or garbled extractions (cricket -ORIGINATED_IN-> Australia killed by association football -ORIGINATED_IN-> cricket).
- **Caveat (overfitting):** the fix was designed by inspecting failures on this same 6K data → must be confirmed on held-out facts (see D27) and on 14B (Kaggle batch2).

## 4c. Scorer audit (50 sampled verdicts from pilot_8b_6k, seed 42) **[measured; checked by Claude, not yet by a human]**
- 25 wrongful-invalidation verdicts, 15 caught-update verdicts, 10 edge→fact matches: **50/50 correct** (95% Wilson interval for precision: 92.9–100%). File: results/handcheck/handcheck_50_checked_by_claude.csv.
- Extra data check: none of the 25 wrongful victims has a later version of the same subject + relation in the data (so no kill was secretly correct). **14 of the 25 victims are the NEW value of an update pair**: Graphiti killed the current value.
- One quirk noted: Graphiti sometimes stores relation direction reversed (Witcher -AUTHOR_OF-> Sapkowski) while the fact text is right; the scorer matches on text + object, so this does not affect verdicts.
- For the paper: a human spot-check of at least a subset is still advisable so the audit can be described as human-verified.

## 4d. Answer-key correction (2026-10-05) **[measured]**
- Found during held-out diagnosis: the v2 pairing could join two facts that share a bare "<name> is " prefix but express DIFFERENT relations ("Vince McMahon is married to …" / "Vince McMahon is a citizen of …"; same for Geoffrey Chaucer). Fix (fc_pairs v3): reject a shared prefix when the remainder still starts with a relation phrase.
- Effect: 6K key unchanged (162 pairs; all 6K results stand); 32K 839 → 837; held-out 160 → 158 pairs (the 4 facts stay as unpaired, should-stay-valid facts). Held-out runs rescored.
- 4c addendum (2026-10-05): the owner reviewed the 50 sampled verdicts and agreed with all of them (human check). The scorer audit can be described as verified by Claude and by the author.

## 5p. HELD-OUT test, FINAL (455 facts disjoint from 6K, 158 pairs; 8B, laptop; graph metrics only) **[measured]**
| Version | Caught (right fact) | Caught (other) | Missed | Wrongful | New facts killed | Total mistakes |
|---|---|---|---|---|---|---|
| Graphiti as-is | 82 | 10 | 2/94 = 2.1% | 40/195 = 20.5% [15–27] | 26 | 42 |
| PR #1729 | 76 | 2 | 14/92 = 15.2% [9–24] | 5/193 = 2.6% [1–6] | 5 | 19 |
| **Our fix** | **86** | 1 | **5/92 = 5.4% [2–12]** | **7/193 = 3.6% [2–7]** | 7 | **12** |
- Paired exact McNemar on "caught by the right fact" (pairs resolved in both runs): **ours vs PR #1729: 11 vs 1, p = 0.006**; ours vs as-is: 9 vs 3, p = 0.15 (n.s.; as-is also catches most updates, partly by accident); main test ours vs PR #1729: 24 vs 1, p < 0.0001.
- Wrongful invalidation: ours 3.6% [1.8–7.3] vs as-is 20.5% [15.4–26.8]: intervals do not overlap. Ours vs PR #1729 (3.6% vs 2.6%): not distinguishable.
- **The fix generalizes to data it was not designed on**: same pattern as the main test (wrongful ≈ PR #1729's level; missed far below PR #1729), no tuning on held-out data.
- All 7 remaining wrongful kills involve a shared entity; remaining misses: 4 blocked by the filter (incl. garbled extractions), 1 LLM did not flag.
