# Missed and Wrongful Updates in Graphiti (“Wrongful Forgetting”)

Research code and results for an empirical study of **how Graphiti, a temporal knowledge-graph memory for AI agents, updates (invalidates) stored facts**: how often it misses real updates, how often it wrongly retires true facts, which pipeline step causes each failure, how MemoryAgentBench's published 7% score for Zep/Graphiti came about, and how proposed fixes behave. Status: **work in progress** (October 2026).

- Planning and full context: [`PROJECT_CONTEXT.md`](PROJECT_CONTEXT.md)
- Findings log (by paper section, each tagged with its evidence): [`notes.md`](notes.md)
- Decision log (every experimental choice with options and reasons): [`decision.md`](decision.md)
- Run log (versions, settings, incidents): [`RUNLOG.md`](RUNLOG.md)
- All runs in one table with 95% intervals: [`results/summary.md`](results/summary.md)

## Key findings so far (8B = Qwen3-8B, 14B = Qwen3-14B, local via Ollama)

| | Graphiti 0.30.2 as-is | PR #1729 (open upstream PR) | Our fix (this repo) |
|---|---|---|---|
| True facts wrongly invalidated, main test (8B) | 35–38% (3 runs) | 0.9% | 2.5% |
| True facts wrongly invalidated, held-out test (8B) | 20.5% | 2.6% | 3.6% |
| Real updates missed, main test (8B) | 0–3% | 28% | 6% |
| Real updates missed, held-out test (8B) | 2.1% | 15.2% | 5.4% |
| QA accuracy, main test (8B, 100 questions) | 65–71% | 62% | 71% |

- **The benchmark protocol drives the published 7%:** fair ingestion (one fact per episode, own timestamps) gives 65–71%; MemoryAgentBench's 9,998-character truncation → 51%; whole truncated chunks as episodes → 38% (now below same-answerer BM25 at 56%).
- **Graphiti's real weakness is over-forgetting**, not missed updates: 20–38% of true facts are invalidated (27% even with 14B), often by unrelated facts, because contradiction candidates come from an unscoped top-10 search and any LLM-flagged candidate is invalidated without a shared-entity check.
- **PR #1729** adds that check but requires exact relation names, so it blocks many real updates. **Our fix** keeps the structural check but compares relation names tolerantly, allows reversed direction, and breaks equal-timestamp ties by arrival order. On held-out facts it catches more updates for the right reason than PR #1729 (paired exact McNemar 11 vs 1, p = 0.006).
- Scorer verified by hand on 50 sampled verdicts (50/50).

## Repository layout

| Path | What it is |
|---|---|
| `harness/graphiti_local.py` | Local Graphiti (FalkorDB + Ollama); logs every LLM call; runaway and hang guards |
| `harness/fc_pairs.py` | Rebuilds the FactConsolidation answer key (old→new fact pairs) |
| `harness/run_build.py` | Builds a graph: one fact per episode, or MemoryAgentBench's chunk protocol (`--protocol mab_chunk`) |
| `harness/score.py` | Missed updates (with step attribution), wrongful invalidations, extraction rate |
| `harness/answer.py` | Answers the 100 benchmark questions the way MemoryAgentBench evaluates Zep |
| `harness/baselines.py` | Same-answerer references: full context, fact-level BM25 |
| `harness/lme.py` | LongMemEval knowledge-update check (build / answer / judge) |
| `harness/mab_protocol.py` | Reproduces MemoryAgentBench's chunking + truncation |
| `harness/entity_types.py` | Entity types passed to Graphiti in all runs |
| `harness/summarize.py` | Collects all scored runs into `results/summary.md` |
| `harness/queue_local*.sh`, `harness/watchdog.sh` | Local experiment queues and stall watchdog |
| `kaggle/` | Kaggle pipeline: `build_dataset.sh`, `kernel_template.py`, `push.py` (batches) |
| `external/patches/` | `pr1729_src.diff`, `pr1940_src.diff` (upstream PRs), `ours_src.diff` (our fix, vs stock 0.30.2) |
| `data/*_pairs.json` | Derived answer keys (6K, 32K, held-out) |
| `results/<run>/` | Per run: `config.json`, `episodes.jsonl`, `llm_calls.jsonl`, `edges.json`, `score.json`, `answers/` |
| `share/` | Plain-language project overview PDF |

## Setup (Ubuntu 24.04; tested on an 8 GB RTX 5050 laptop and Kaggle 2× T4)

```bash
# Python env (pinned)
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.lock

# Graph database: FalkorDB v4.22.0 (the 6.x image breaks graphiti-core 0.30.2)
docker run -d --name falkordb -p 127.0.0.1:6380:6379 \
  falkordb/falkordb@sha256:4ac83f55062d364dcf151692635138b0bd2e12578019a56eb86ef53d067b116b

# Models (Ollama 0.34.4)
ollama pull qwen3:8b && ollama pull nomic-embed-text
ollama create qwen3-8b-12k -f configs/Modelfile.qwen3-8b-12k     # 12K context, temperature 0

# Patched Graphiti variants (separate envs)
for v in pr1729 pr1940 ours; do uv venv --python 3.12 .venv-$v && uv pip install --python .venv-$v/bin/python -r requirements.lock; done
patch -p1 -d .venv-pr1729/lib/python3.12/site-packages < external/patches/pr1729_src.diff
patch -p1 -d .venv-pr1940/lib/python3.12/site-packages < external/patches/pr1940_src.diff
patch -p1 -d .venv-ours/lib/python3.12/site-packages   < external/patches/ours_src.diff
```

## Data (not stored in the repo; re-download)

- **MemoryAgentBench** (MIT): `huggingface.co/datasets/ai-hyz/MemoryAgentBench`, file `data/Conflict_Resolution-00000-of-00001.parquet` → `data/mab/data/`. Code used for protocol checks: `github.com/HUST-AI-HYZ/MemoryAgentBench` at commit `538026089d1a`, cloned into `external/MemoryAgentBench/`.
- **LongMemEval**: `huggingface.co/datasets/xiaowu0162/longmemeval-cleaned`, file `longmemeval_oracle.json` → `data/longmemeval/`.
- Then: `.venv/bin/python harness/fc_pairs.py` (and `... factconsolidation_sh_32k`) regenerates the answer keys.

## Running

```bash
export SEMAPHORE_LIMIT=4
.venv/bin/python harness/run_build.py --run-id my_run                 # build (fact per episode)
.venv/bin/python harness/score.py results/my_run                      # missed / wrongful / extraction
.venv/bin/python harness/answer.py results/my_run                     # 100 FC questions
GRAPHITI_PATCH=ours .venv-ours/bin/python harness/run_build.py --run-id my_ours_run
.venv/bin/python harness/summarize.py                                 # results/summary.md
```
Kaggle: `bash kaggle/build_dataset.sh` then `.venv/bin/python kaggle/push.py <batch>` (requires a Kaggle API token in `~/.kaggle/`).

## Notes

- No API keys or tokens are stored in this repository. All experiments ran on local or free Kaggle GPUs.
- Upstream code: Graphiti (Apache-2.0); PR diffs are reproduced unchanged from the upstream pull requests and credited to their authors.
- License for this repository's own code: not yet chosen.
