"""Answer the 100 FactConsolidation questions from a built graph, the way MemoryAgentBench does for Zep.

Mirrors external/MemoryAgentBench @ 5380260:
- retrieval query = the text after "Now Answer the Question:" in the FC rag_agent query template, cut at
  399 characters (methods/zep.py::get_retrieval_query, agent.py::_handle_zep_agent);
- retrieve 10 edges, 10 nodes, 10 episodes (retrieve_num 10) and format them with MAB's TEMPLATE
  (facts with "valid_at - invalid_at" date ranges);
- answer with MAB's llm_response prompt around the FC query template;
- score with substring_exact_match (MAB README: the FC metric), using MAB's normalize_answer.
Differences (state in the paper): local Graphiti instead of Zep Cloud; answering model is the local
qwen3-8b-12k instead of gpt-4o-mini; no Zep thread "user context" block (MAB fetched it but its TEMPLATE
never inserts it).

Variants:
  all        : default Graphiti retrieval (invalidated edges included, as Zep returns them)
  valid_only : edges with invalid_at set are dropped before taking the top 10 (RQ5)

Usage: .venv/bin/python harness/answer.py results/<run_id> [--source factconsolidation_sh_6k]
"""

import argparse
import asyncio
import json
import re
import string
import sys
from pathlib import Path

from openai import AsyncOpenAI

from graphiti_local import LLM_MODEL, OLLAMA_URL, make_graphiti

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'external/MemoryAgentBench'))
from utils.templates import BASE_TEMPLATES  # noqa: E402

from graphiti_core.search.search_config_recipes import COMBINED_HYBRID_SEARCH_RRF  # noqa: E402

# Verbatim copy of MAB methods/zep.py::TEMPLATE (that module imports the zep_cloud SDK).
TEMPLATE = """
FACTS and ENTITIES represent relevant context to the current conversation.

# These are the most relevant facts and their valid date ranges. If the fact is about an event, the event takes place during this time.
# format: FACT (Date range: from - to)

{facts}


# These are the most relevant entities
# ENTITY_NAME: entity summary

{entities}


# These are the most relevant episodes.
# format: EPISODE

{episodes}

"""

QUERY_TEMPLATE = BASE_TEMPLATES['factconsolidation']['query']['rag_agent']
SYSTEM_PROMPT = 'You are a helpful expert assistant answering questions from users based on the provided context.'
USER_PROMPT = """Your task is to briefly answer the question. You are given the following context from the previous conversation. If you don't know how to answer the question, abstain from answering.

{context}


{question}


Answer:"""


def normalize_answer(text: str) -> str:  # MAB utils/eval_other_utils.py::normalize_answer
    text = text.lower()
    text = ''.join(ch for ch in text if ch not in string.punctuation)
    text = re.sub(r'\b(a|an|the)\b', ' ', text)
    return ' '.join(text.split())


def substring_em(prediction: str, golds: list[str]) -> bool:
    return any(normalize_answer(g) in normalize_answer(prediction) for g in golds)


def retrieval_query(full_query: str) -> str:
    m = re.search(r'Now Answer the Question:\s*(.*)', full_query, re.DOTALL)
    return (m.group(1) if m else full_query)[:399]


def compose_context(edges, nodes, episodes) -> str:
    def rng(e):
        return f"{e.valid_at if e.valid_at else 'date unknown'} - {e.invalid_at if e.invalid_at else 'present'}"
    return TEMPLATE.format(
        facts='\n'.join(f'  - {e.fact} ({rng(e)})' for e in edges),
        entities='\n'.join(f'  - {n.name}: {n.summary}' for n in nodes),
        episodes='\n'.join(f'  - Content: {ep.content}' for ep in episodes),
        context_block='',
    )


async def main(run_dir: Path, source: str, n: int | None = None) -> dict:
    data = json.loads((ROOT / f'data/{source}_pairs.json').read_text())
    config = json.loads((run_dir / 'config.json').read_text())
    group = config['run_id'].replace('-', '_')
    out_dir = run_dir / 'answers'
    out_dir.mkdir(exist_ok=True)
    graphiti = make_graphiti(out_dir, database=group)  # answer-time LLM calls are not used; logs stay separate
    llm = AsyncOpenAI(api_key='ollama', base_url=OLLAMA_URL)

    wide = COMBINED_HYBRID_SEARCH_RRF.model_copy(deep=True)
    wide.limit = 30
    narrow = COMBINED_HYBRID_SEARCH_RRF.model_copy(deep=True)
    narrow.limit = 10

    results = {'all': [], 'valid_only': []}
    qa = list(zip(data['questions'], data['answers'], strict=True))[:n]
    for qi, (question, golds) in enumerate(qa):
        full_query = QUERY_TEMPLATE.format(question=question)
        rq = retrieval_query(full_query)
        res10 = await graphiti.search_(rq, config=narrow, group_ids=[group])
        res30 = await graphiti.search_(rq, config=wide, group_ids=[group])
        variants = {
            'all': res10.edges[:10],
            'valid_only': [e for e in res30.edges if e.invalid_at is None][:10],
        }
        for name, edges in variants.items():
            context = compose_context(edges, res10.nodes[:10], res10.episodes[:10])
            resp = await llm.chat.completions.create(
                model=LLM_MODEL, temperature=0.0, reasoning_effort='none',
                messages=[{'role': 'system', 'content': SYSTEM_PROMPT},
                          {'role': 'user', 'content': USER_PROMPT.format(context=context, question=full_query)}],
            )
            pred = resp.choices[0].message.content or ''
            results[name].append({
                'qi': qi, 'question': question, 'gold': golds, 'prediction': pred,
                'correct': substring_em(pred, golds),
                'n_edges': len(edges), 'n_invalid_edges': sum(e.invalid_at is not None for e in edges),
                'context_chars': len(context),
            })
        if qi % 20 == 0:
            print(f'[{qi + 1}/{len(qa)}] all={sum(r["correct"] for r in results["all"])} '
                  f'valid_only={sum(r["correct"] for r in results["valid_only"])}', flush=True)

    summary = {
        'run': run_dir.name,
        'answer_model': LLM_MODEL,
        'metric': 'substring_exact_match (MAB)',
        **{f'accuracy_{k}': round(sum(r['correct'] for r in v) / len(v), 3) for k, v in results.items()},
        **{f'mean_context_chars_{k}': round(sum(r['context_chars'] for r in v) / len(v)) for k, v in results.items()},
    }
    (out_dir / 'answers.json').write_text(json.dumps({'summary': summary, **results}, indent=1, ensure_ascii=False))
    await graphiti.close()
    return summary


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('run_dir', type=Path)
    p.add_argument('--source', default='factconsolidation_sh_6k')
    p.add_argument('--n', type=int, default=None, help='only the first N questions (for testing)')
    a = p.parse_args()
    print(json.dumps(asyncio.run(main(a.run_dir, a.source, a.n)), indent=1))
