"""Answer-only reference points with the same answering model as answer.py (no graph building).

  full_context : the whole FactConsolidation context (all numbered facts) in the prompt, with MAB's
                 long_context_agent query template ("newer fact has larger serial number").
  bm25_facts   : top-10 facts by BM25 over individual numbered facts (serial numbers kept), with MAB's
                 rag_agent query template. MAB's own BM25 baseline retrieves text chunks, so this is a
                 fact-level variant; state it as such.
Metric: MAB substring_exact_match.

Usage: .venv/bin/python harness/baselines.py <out_name> [--source factconsolidation_sh_6k] [--n N]
Writes results/<out_name>/baselines.json
"""

import argparse
import asyncio
import collections
import glob
import json
import math
import os
import re
import sys
from pathlib import Path

import pandas as pd
from openai import AsyncOpenAI

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'external/MemoryAgentBench'))
from utils.templates import BASE_TEMPLATES  # noqa: E402

from answer import SYSTEM_PROMPT, USER_PROMPT, substring_em  # noqa: E402

OLLAMA_URL = os.environ.get('OLLAMA_URL', 'http://localhost:11434/v1')
LLM_MODEL = os.environ.get('LLM_MODEL', 'qwen3-8b-12k')
LC_QUERY = BASE_TEMPLATES['factconsolidation']['query']['long_context_agent']
RAG_QUERY = BASE_TEMPLATES['factconsolidation']['query']['rag_agent']


def tokenize(s: str) -> list[str]:
    return re.findall(r'\w+', s.lower())


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.toks = [tokenize(d) for d in docs]
        self.avg = sum(map(len, self.toks)) / len(self.toks)
        df = collections.Counter(t for d in self.toks for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.k1, self.b = k1, b

    def top(self, query: str, k: int) -> list[int]:
        q = tokenize(query)
        scores = []
        for i, d in enumerate(self.toks):
            tf = collections.Counter(d)
            s = sum(self.idf.get(t, 0) * tf[t] * (self.k1 + 1) /
                    (tf[t] + self.k1 * (1 - self.b + self.b * len(d) / self.avg)) for t in q if t in tf)
            scores.append((s, i))
        return [i for _, i in sorted(scores, reverse=True)[:k]]


async def main(out_name: str, source: str, n: int | None) -> dict:
    data = json.loads((ROOT / f'data/{source}_pairs.json').read_text())
    df = pd.read_parquet(glob.glob(str(ROOT / 'data/mab/data/Conflict_Resolution-*.parquet'))[0])
    context = df[df.metadata.apply(lambda m: m['source']) == source].iloc[0]['context']
    numbered = [f"{f['serial']}. {f['text']}" for f in data['facts']]
    bm25 = BM25(numbered)
    llm = AsyncOpenAI(api_key='ollama', base_url=OLLAMA_URL)

    async def ask(ctx: str, query: str) -> str:
        r = await llm.chat.completions.create(
            model=LLM_MODEL, temperature=0.0, reasoning_effort='none',
            messages=[{'role': 'system', 'content': SYSTEM_PROMPT},
                      {'role': 'user', 'content': USER_PROMPT.format(context=ctx, question=query)}])
        return r.choices[0].message.content or ''

    results = {'full_context': [], 'bm25_facts': []}
    qa = list(zip(data['questions'], data['answers'], strict=True))[:n]
    for qi, (question, golds) in enumerate(qa):
        lc = await ask(context, LC_QUERY.format(question=question))
        top = '\n'.join(numbered[i] for i in sorted(bm25.top(question, 10)))
        rag = await ask(top, RAG_QUERY.format(question=question))
        for name, pred in (('full_context', lc), ('bm25_facts', rag)):
            results[name].append({'qi': qi, 'question': question, 'gold': golds, 'prediction': pred,
                                  'correct': substring_em(pred, golds)})
        if qi % 20 == 0:
            print(f'[{qi + 1}/{len(qa)}] ' + ' '.join(f'{k}={sum(r["correct"] for r in v)}' for k, v in results.items()),
                  flush=True)
    summary = {'answer_model': LLM_MODEL, 'source': source, 'metric': 'substring_exact_match (MAB)',
               **{f'accuracy_{k}': round(sum(r['correct'] for r in v) / len(v), 3) for k, v in results.items()}}
    out = ROOT / 'results' / out_name
    out.mkdir(parents=True, exist_ok=True)
    (out / 'baselines.json').write_text(json.dumps({'summary': summary, **results}, indent=1, ensure_ascii=False))
    return summary


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('out_name')
    p.add_argument('--source', default='factconsolidation_sh_6k')
    p.add_argument('--n', type=int, default=None)
    a = p.parse_args()
    print(json.dumps(asyncio.run(main(a.out_name, a.source, a.n)), indent=1))
