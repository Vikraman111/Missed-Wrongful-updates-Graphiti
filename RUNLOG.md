# Run log

## 2026-10-04: environment
- Python 3.12.3, venv at `.venv` (created with uv 0.10.8)
- graphiti-core 0.30.2 with the falkordb extra (falkordb client 1.7.1); full pins in `requirements.lock`
- Ollama 0.34.4 (system service)
- Docker / FalkorDB: not yet installed

## 2026-10-04: setup + smoke tests (all local, $0)
- Docker 29.1.3. The current login session lacks the docker group (user systemd started Oct 1), so docker runs via `sg docker -c "..."` until a reboot.
- FalkorDB: `falkordb/falkordb@sha256:4ac83f55062d364dcf151692635138b0bd2e12578019a56eb86ef53d067b116b` (v4.22.0) on 127.0.0.1:6380, because system redis-server already uses 6379. The `latest` image (FalkorDB 6.0.1) breaks graphiti-core 0.30.2: `db.idx.fulltext.createNodeIndex` signature changed.
- Ollama models: qwen3:8b (Q4_K_M, 8.2B) -> derived `qwen3-8b-12k` (num_ctx 12288, temp 0; configs/Modelfile.qwen3-8b-12k), 6.6/8.1 GB VRAM; embeddings nomic-embed-text (768-d). Ollama's default context was only 4096.
- Qwen3 thinking: `reasoning_effort: "none"` disables it on Ollama's OpenAI endpoint; `think: false` does NOT. ~10x faster.
- Harness: harness/graphiti_local.py (logs every LLM call to results/<run>/llm_calls.jsonl), harness/smoke.py, harness/entity_types.py, harness/fc_pairs.py.
- MemoryAgentBench clone: external/MemoryAgentBench @ 538026089d1a8a8eff05121d0db89b388f360eba (2026-09-25).

### Smoke test (9 facts incl. pairs 0->306, 3->36; one fact per episode; qwen3-8b-12k)
- Default (no entity types): 30 LLM calls, 0 parse failures, ~7 s/fact; only 1/9 facts became an edge. The node extractor drops objects (London, Fatah, wide receiver), so extract_edges drops the edge.
- With ENTITY_TYPES (9 types): 6/9 facts became edges, 0 parse failures, ~8 s/fact.
  - Pair 3->36 (Hines Ward wide receiver -> cornerback): missed, at extraction ("cornerback" not extracted, so the edge was dropped).
  - Pair 0->306 (Thomas Kyd London -> Leeds): the London edge was never created (extraction); the Leeds edge got valid_at = fact 0's time (timestamp copied from previous-episode context, not its own reference time).
  - resolve_edge's invalidation candidates = top-10 unscoped hybrid search over the whole graph (matches issue #1728).
