# Decision log

One entry per decision: what was decided, the options considered, and why. Newest at the bottom. These feed the paper's "experimental choices" and "limitations" sections and help answer reviewers.

---

### D1 (2026-10-04). Research topic: Graphiti missed vs. wrongful invalidation
- **Options:** stage-level model sensitivity (original idea); Graphiti search-recipe study; memory erasure attacks; memory placement vs. prompt cache; GEPA vs. bigger model; ontology update rules; GraphRAG on changing corpora; others.
- **Decision:** measure Graphiti's missed updates and wrongful invalidations, attribute failures to pipeline steps, test whether MemoryAgentBench's 7% is a protocol artifact, evaluate the open fixes (PRs #1729, #1940).
- **Why:** the only idea with a verified gap after novelty checks. The ontology rule (REAL 2606.10694), GraphRAG updates (TG-RAG 2510.13590) and write-quality audits (MEMAUDIT 2605.02199) were already published. It fits the $10 budget and the laptop.

### D2 (2026-10-04). Run everything locally; spend money only on a small reference run
- **Options:** hosted large model everywhere ($50–150+); fully local.
- **Decision:** local graph building, embeddings and answering; at most a few dollars for a strong-model reference run, after an estimate and owner approval.
- **Why:** owner's budget is about $10.

### D3 (2026-10-04). Lightweight Python harness instead of the dmas-memory testbed
- **Why:** dmas-memory needs ~10 containers and ~12 GB RAM; the laptop has 15 GB, often mostly used.

### D4 (2026-10-04). Graph database: FalkorDB v4.22.0 on port 6380
- **Options:** Neo4j; FalkorDB latest (6.0.1); FalkorDB 4.x.
- **Decision:** FalkorDB v4.22.0, pinned by digest, on port 6380.
- **Why:** lighter than Neo4j (70 MB RAM); 6.0.1 breaks graphiti-core 0.30.2; system redis uses 6379.

### D5 (2026-10-04). Graphiti version: graphiti-core 0.30.2
- **Why:** latest release at setup; neither proposed fix is in it, so stock vs. patched comparisons are clean.

### D6 (2026-10-04). Local model setup: Qwen3-8B Q4_K_M, 12K context, thinking off, json_schema mode
- **Why:** largest model that fits the 8 GB GPU; 12K context fits in VRAM (6.6 GB) while Ollama's default 4K could truncate prompts; `reasoning_effort: none` makes it ~10x faster; json_schema mode gave 0 parse failures (json_object mode is known to make local models echo the schema, Graphiti issue #1920).

### D7 (2026-10-04). Answer key reconstructed from fact templates
- **Options:** MQuAKE original release; reconstruct from FC text.
- **Decision:** reconstruct by splitting each fact at its template connector and grouping by subject + relation (`harness/fc_pairs.py`).
- **Why:** the HF data has no pair metadata; the reconstruction gives clean pairs (143 in 6K, no ambiguous groups) without any annotation.

### D8 (2026-10-04). Use Graphiti entity types for every configuration
- **Options:** default (no entity types); custom extraction instructions; entity types.
- **Decision:** pass 9 entity types (`harness/entity_types.py`) in all runs.
- **Why:** without them Qwen3-8B extracted 1/9 smoke-test facts; with them 6/9. Entity types are a documented Graphiti feature, not a hack. Must be stated in the paper and kept identical across configurations.

### D9 (2026-10-04). Next step: full 6K pilot with Qwen3-8B, then a bigger model on Kaggle
- **Options:** (1) full local 6K run with 8B; (2) bigger model on Kaggle free GPUs; (3) small paid hosted run.
- **Decision:** (1) now, then (2).
- **Why:** (1) is free and gives the real per-step loss numbers for the 8B model; extraction failures seen in the smoke test mean a bigger model is likely needed for a fair test of invalidation, and Kaggle keeps it free. Owner delegated the choice.

### D10 (2026-10-04). Block sleep during runs with systemd-inhibit
- **Why:** the laptop suspended mid-run (one episode logged 7,208 s; journal shows a resume at 12:51). `systemd-inhibit --what=sleep:idle:handle-lid-switch` blocks sleep only while the run is active, with no system setting changed. Per-episode timings that include a suspend are excluded from speed estimates.

### D11 (2026-10-04). Runaway guard: cap output at 2,048 tokens; retries at temperature 0.4
- **Problem:** in the first baseline attempt, one `extract_nodes` call looped inside a JSON array (`"episode_indices": [0, 1, 2, ... 759 ...]`) for 570 s to the 16,384-token limit, then failed to parse; Graphiti retries up to 4 times (tenacity, 5–120 s waits), and at temperature 0 each retry reproduces the same loop (~40 min per fact).
- **Decision:** `MAX_OUTPUT_TOKENS=2048` (one-fact episodes need a few hundred tokens) and `RETRY_TEMPERATURE=0.4` for Graphiti's automatic retries only (first attempts stay at 0). Applied identically to all configurations; every call logs `attempt` and `temperature`.
- **Consequence:** the first baseline attempt (63 facts, no guard) was discarded and restarted so all runs share identical settings.

### D12 (2026-10-04). Decompose MemoryAgentBench's protocol instead of replicating big chunks locally
- **Options:** (a) replicate MAB exactly: 4,096-token chunks (~17,400 chars, ~150 facts) as single episodes; (b) ablations that isolate each protocol effect with one fact per episode.
- **Decision:** (b) locally: B = only the 319 facts that survive MAB's 9,998-char cut (truncation effect); C = same facts with one shared timestamp per MAB chunk (truncation + timestamp collisions). (a) moves to a bigger model with a larger context (Kaggle).
- **Why:** extracting ~150 facts in one call overflows the 8B model's 12K context, which would measure our hardware limit, not Graphiti.

### D13 (2026-10-04). Evaluate PRs #1729 and #1940 as patched copies of graphiti-core 0.30.2
- **Decision:** separate virtualenvs `.venv-pr1729`, `.venv-pr1940`, `.venv-both`, created from `requirements.lock` and patched with the PRs' source diffs (tests excluded; saved in `external/patches/`). PR heads: #1729 af574de, #1940 4e3c36b (both open, unmerged on 2026-10-04). Both apply cleanly to 0.30.2; applying both gives only line offsets.
- **Why:** keeps each configuration isolated and reproducible; the main `.venv` was verified unpatched (separate inodes).

### D14 (2026-10-04). Answer step mirrors MemoryAgentBench's Zep evaluation
- Retrieval query = text after "Now Answer the Question:" cut at 399 chars; top 10 edges + 10 nodes + 10 episodes (COMBINED_HYBRID_SEARCH_RRF); MAB's context template and answer prompt; metric `substring_exact_match` (MAB README). Differences: local Graphiti instead of Zep Cloud; local qwen3-8b-12k instead of gpt-4o-mini for answering. A `valid_only` variant drops invalidated edges before taking the top 10 (RQ5).

### D15 (2026-10-04). Local queue order
- Baseline → truncation ablation → truncation+time ablation → baseline repeat 2 → PR #1729 → PR #1940 → both → baseline repeat 3. RQ1 first, then the variance needed to interpret fix effects, then fixes.

### D16 (2026-10-04). Trim the local queue to the core runs; move fixes and repeats to Kaggle
- **Problem:** the full local queue (8 builds) would take ~9–10 h and occupy the laptop GPU the whole time.
- **Decision:** locally run only the baseline, the truncation ablation and the truncation+time ablation (~3.5 h; answers RQ1). PR #1729 / #1940 / both and baseline repeats run on Kaggle's free GPUs, which can run jobs in parallel and leave the laptop free.
- **Why:** owner's time and laptop use; fixes are better judged with a stronger model anyway (8B extraction losses).

### D17 (2026-10-04). Answer key v2 and scorer refinements
- **Pairing:** consider every connector occurrence and keep the longest prefix shared by exactly two facts (v1 missed pairs whose object contains " of "). 6K 143 → 162 pairs, no pairs removed; facts unchanged, so queued runs are unaffected.
- **Scorer:** "caught" now requires the old edge to be closed at the new fact's own reference time (otherwise `caught_by_other_fact`); wrongful invalidations record the killer fact and whether killer and victim share an entity.
- **Why:** a manual check of the mid-run results found 6 "caught" pairs killed by unrelated facts and one "wrongful" case that was a real update missed by v1 pairing.

### D18 (2026-10-04). Kaggle setup: bundled FalkorDB, Ollama per GPU, uv-built venvs
- **Probe (kernel graphiti-env-probe v1):** Kaggle image = Ubuntu 24.04.5, glibc 2.39, Python 3.13, uv preinstalled, root, 31 GB RAM, 20 GB disk, 4 CPUs, no Docker. In this run: **no GPU and no internet** → account phone verification required.
- **Graph DB:** Docker unavailable, apt redis is 7.0. Decision: ship the exact pinned FalkorDB v4.22.0 binaries (redis-server 8.10.2 + falkordb.so from the pinned image) with their Debian-13 libraries and run them through the bundled `ld-linux` loader. Tested on the laptop (same glibc 2.39 as Kaggle) outside Docker: module graph ver 42200 loads, queries work.
- **Plan:** one Ollama server per GPU (CUDA_VISIBLE_DEVICES, ports 11434/11435), same Modelfile settings (num_ctx 12288, temp 0), venvs built with uv from requirements.lock (Python 3.12), harness and data uploaded as a private Kaggle dataset; results downloaded into results/.

### D19 (2026-10-04). Same-answerer reference points (answer-only)
- **Decision:** `harness/baselines.py`: full context (all numbered facts in the prompt, MAB long-context query) and fact-level BM25 top-10 (MAB RAG query), with the same local answering model as the graph runs.
- **Why:** the baseline graph scored 67% vs MAB's published 7% for Zep; without same-answerer baselines a reviewer cannot tell how much of the gap comes from the answering model vs the memory system. Fact-level BM25 differs from MAB's chunk-level BM25 (state it).

### D20 (2026-10-04). Kaggle batch 1 design (2× T4, one queue per GPU)
- GPU 0: 14B baseline (model-size question) → 8B baseline on Kaggle hardware (apples-to-apples with the fix runs) → answer-only baselines with the 14B answerer.
- GPU 1: PR #1729 (8B) → PR #1940 (8B) → both (8B) → answer-only baselines with the 8B answerer.
- A short smoke kernel (15 facts per GPU, 8B and 14B) runs first to validate the Kaggle setup.
- D18 addendum (smoke attempts): v1 failed because Kaggle auto-extracts uploaded archives (bundle.tar.gz → proj/); v2 failed because Ollama ≥0.5 ships .tar.zst and the Kaggle image lacks `zstd` (install script aborts). Fixes: accept the unpacked tree; `apt-get install zstd patch` before installing Ollama; all setup logs copied to results/kaggle_logs on exit.
- D20 addendum: smoke v3 failed because Kaggle's auto-extraction also stripped the execute bit from falkordb.so (Redis refuses to load modules without it); fixed with `chmod -R a+rx` plus a readiness check. Smoke v4 passed; batch1 pushed 2026-10-04 ~15:10 IST. Expected: GPU 0 ~7 h, GPU 1 ~7.5 h.
- D20 addendum 2: batch1 v1 failed at line 13 (JSON 'null' injected into Python); push.py now injects repr(jobs). batch1 v2 pushed 15:23 IST.

### D21 (2026-10-04). Second local queue while Kaggle batch 1 runs
- (1) answer-only baselines with the 8B answerer (full context, fact-level BM25); (2) **exact MAB protocol replication**: truncated 4,096-token chunks (≤9,998 chars ≈ 2.6K tokens, ~100–170 facts) as single Graphiti episodes, chunk i at BASE+i min, `MAX_OUTPUT_TOKENS=9000` because one extraction call must list ~100+ facts (the 2,048 runaway cap would truncate it); (3) baseline repeat r2 for variance.
- **Why:** the decomposition (truncation, timestamps) explains 67% → 51% but not the gap to 7%; whole-chunk extraction is the remaining protocol factor and fits the 8B model's 12K context when chunks are truncated as MAB did. Untruncated chunks (~4.3K tokens in, ~10K out) need a larger context → Kaggle.

### D22 (2026-10-04). Hang guard: LLM client timeout + automatic model unload; watchdog fix
- **Incident:** pilot_8b_6k_r2 stopped at fact 109 (17:29). Ollama 0.34.4's runner wedged: chat requests hung 10 min then returned HTTP 500, GPU at 0%, even a one-line test request got no reply. `ollama stop` completed only after the hung client was killed; the model then reloaded and worked.
- **Decision:** every LLM call has a 300 s client timeout (`LLM_TIMEOUT_S`, no SDK retries); on timeout the harness runs `ollama stop <model>` and retries the call once; timeouts are logged per call. Verified with a forced 0.05 s timeout (unload + retry + clean error, normal calls work afterwards). r2 resumed with `--resume` from fact 109 (the interrupted fact is re-run; nothing was saved for it).
- **Watchdog bug:** `find -newermt "-20 minutes"` is rejected by this system's find (bfs), so stall detection only worked through the queue-log fallback (it still caught this stall after 20 min). Replaced with `stat -c %Y` mtime arithmetic.
- **Note for the paper (reproducibility):** the hang is an inference-server issue, not Graphiti; runs affected are resumed, and per-call logs record it.
- **Kaggle batch 1** was launched before this guard and cannot be patched mid-run; if it hangs, the affected job stalls until Kaggle's 12-h limit (status file will show it).

### D23 (2026-10-04). One summary table with 95% Wilson intervals
- `harness/summarize.py` collects every scored run (and answer-only baselines) into `results/summary.md` / `summary.csv`. Wilson score intervals because several counts are small or near 0/1 (e.g. 0/46 missed, 7/8 missed). Paired/bootstrap tests between specific configurations come later in the analysis notebook.

### D24 (2026-10-04). Batch 1 imported; next step is our own fix (tolerant replaceability check)
- Kaggle runs copied into results/ (kg_*), summary regenerated.
- **Decision:** build and test our own fix on top of PR #1729: same structural guard, but relation names compared after normalization/similarity and direction-tolerant entity matching. Also the two gaps neither PR touches: equal-timestamp tie-break and same-episode comparison.
- **Why:** #1729 removes wrongful invalidation (35% → 1%) but its exact relation-name test blocks 28% of legitimate updates (inspected: inconsistent LLM relation names, flipped direction). A fix that keeps the guard and recovers updates is a clear, measurable contribution.

### D25 (2026-10-04). Our fix: tolerant replaceability on top of PR #1729 + equal-timestamp tie-break
- **Change (`external/patches/ours_src.diff`, relative to stock 0.30.2, includes PR #1729):**
  1. `_could_replace`: same two entities in either direction → allowed; otherwise one shared entity in **either position** and **similar relation names** (content tokens after dropping function words like is/was/of/in; tokens match if equal or share a 5-character stem; ≥50% of the longer token list matched).
  2. `resolve_edge_contradictions`: equal `valid_at` → the later-created (later-arriving) fact supersedes the earlier one.
- **Offline check before running (on existing graphs):** would allow 21/23 updates that PR #1729 blocked; would still allow only 4/73 attributable wrongful kills from the 8B baseline.
- **Known trade-off:** generic shared verbs can make different relations look similar (e.g. PLAYS_POSITION ≈ PLAYS_FOR). Measured, not assumed.
- **Credit:** builds directly on PR #1729's structural guard (author credited in the paper).
- Runs: local `ours_8b_6k` (fair protocol, 8B); Kaggle batch2 (ours 14B, PR #1729 14B, ours 8B, ours on shared-time setup = tie-break test, PR #1729 8B repeat), launched after an interim check of the local run.

### D26 (2026-10-04). Scorer hand-check sample
- `results/handcheck/handcheck_50.csv`: 25 wrongful-invalidation verdicts, 15 caught-update verdicts, 10 edge→fact matches from pilot_8b_6k (seed 42). The owner labels yes/no; agreement = scorer precision, reported in the paper.

### D27 (2026-10-04). Held-out confirmation of our fix
- **Problem:** our fix was designed by inspecting failures on the 6K facts, so 6K results alone could be overfit.
- **Decision:** held-out set `data/factconsolidation_heldout_pairs.json`: from the 32K context minus every 6K fact (1,855 facts), 160 random complete old→new pairs + 135 random unpaired facts (seed 7) = 455 facts, same size as the 6K test, zero overlap with 6K. Run Graphiti as-is, PR #1729 and our fix on it (8B, laptop); graph metrics only (the set has no aligned questions). A contiguous window was rejected: pairs are spread out, so 455 consecutive facts contain only 52 complete pairs.
- **Rule from here on:** no further tuning of the fix on 6K; held-out numbers are the ones that test the fix.
- D27 addendum (2026-10-05): LongMemEval knowledge-update check (78 questions, oracle split; ~915 user messages per configuration, ~2.5 h/config on the laptop) put on hold by the owner; to be done after the core steps.

### D28 (2026-10-05). Answer key v3 (reject "<name> is " pairs spanning two relations); scorer audit done by Claude
- fc_pairs v3 rejects a shared prefix whose remainder still starts with a relation phrase. 6K unchanged; held-out 160 → 158 pairs; held-out runs rescored. No fix tuning was done on held-out data (diagnosis only).
- Scorer audit: 50/50 sampled verdicts correct (performed by Claude at the owner's request); a human spot-check is still advisable before the paper claims a human audit.
- D28 addendum: owner reviewed the hand-check sheet and agreed with the verdicts (human verification done).
