"""LongMemEval knowledge-update check (oracle split; 78 questions): build → answer → judge.

build : one Graphiti graph per question (group `<run_id>_q<i>`), fed the USER messages of the question's
        evidence sessions in order, as `EpisodeType.message` ("user: …"). reference_time = the session's
        real date + one minute per message position (keeps messages ordered; no equal timestamps).
answer: per question, hybrid search (COMBINED_HYBRID_SEARCH_RRF, top 10 edges/nodes/episodes) in that
        question's graph; answer with the local model. Variants: `all` (default retrieval) and
        `valid_only` (invalidated edges dropped before taking the top 10).
judge : LongMemEval's official knowledge-update / abstention judge prompt (verbatim from
        xiaowu0162/LongMemEval src/evaluation/evaluate_qa.py), temperature 0, max_tokens 10,
        label = 'yes' in response.lower(); judged by a LOCAL model (no paid API).

Usage:
  python harness/lme.py build  --run-id lme_base_8b [--limit N]
  python harness/lme.py answer --run-id lme_base_8b
  python harness/lme.py judge  --run-id lme_base_8b [--judge-model qwen3-8b-12k]
"""

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path

from graphiti_core.nodes import EpisodeType
from graphiti_core.search.search_config_recipes import COMBINED_HYBRID_SEARCH_RRF
from openai import AsyncOpenAI

from entity_types import ENTITY_TYPES
from graphiti_local import EMBED_MODEL, LLM_MODEL, OLLAMA_URL, make_graphiti

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data/longmemeval/longmemeval_oracle.json'

KU_TEMPLATE = ("I will give you a question, a correct answer, and a response from a model. Please answer yes if the "
               "response contains the correct answer. Otherwise, answer no. If the response contains some previous "
               "information along with an updated answer, the response should be considered as correct as long as "
               "the updated answer is the required answer.\n\nQuestion: {}\n\nCorrect Answer: {}\n\nModel Response: {}"
               "\n\nIs the model response correct? Answer yes or no only.")
ABS_TEMPLATE = ("I will give you an unanswerable question, an explanation, and a response from a model. Please answer "
                "yes if the model correctly identifies the question as unanswerable. The model could say that the "
                "information is incomplete, or some other information is given but the asked information is not."
                "\n\nQuestion: {}\n\nExplanation: {}\n\nModel Response: {}\n\nDoes the model correctly identify the "
                "question as unanswerable? Answer yes or no only.")

ANSWER_SYSTEM = 'You are a helpful assistant with a memory of past conversations with the user.'
ANSWER_USER = """Below are facts and entities retrieved from your memory of past conversations with the user, with the time range during which each fact was valid ("present" means still valid).

{context}

Current date: {date}

Using only this memory, answer the user's question briefly. If the memory does not contain the answer, say you don't know.

Question: {question}
Answer:"""


def ku_questions() -> list[dict]:
    return [x for x in json.loads(DATA.read_text()) if x['question_type'] == 'knowledge-update']


def parse_date(s: str) -> datetime:
    # e.g. "2023/05/25 (Thu) 20:21"
    return datetime.strptime(s.split(' (')[0] + ' ' + s.split(') ')[-1], '%Y/%m/%d %H:%M').replace(tzinfo=timezone.utc)


async def build(args) -> None:
    qs = ku_questions()[: args.limit] if args.limit else ku_questions()
    run_dir = ROOT / 'results' / args.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    done_path = run_dir / 'questions_done.jsonl'
    done = {json.loads(line)['qi'] for line in done_path.read_text().splitlines()} if done_path.exists() else set()
    cfg_path = run_dir / 'config.json'
    if not cfg_path.exists():
        cfg_path.write_text(json.dumps({
            'run_id': args.run_id, 'benchmark': 'LongMemEval oracle, knowledge-update', 'n_questions': len(qs),
            'ingest': 'user messages only, EpisodeType.message, session date + 1 min per message',
            'llm_model': LLM_MODEL, 'embed_model': EMBED_MODEL, 'graphiti_core': version('graphiti-core'),
            'graphiti_patch': os.environ.get('GRAPHITI_PATCH', 'none'), 'python': sys.executable,
            'host': os.uname().nodename, 'llm_url': OLLAMA_URL, 'entity_types': True,
            'started': datetime.now(timezone.utc).isoformat()}, indent=1))
    t_all = time.time()
    with (run_dir / 'episodes.jsonl').open('a') as ep_log, done_path.open('a') as done_log:
        for qi, q in enumerate(qs):
            if qi in done:
                continue
            group = f'{args.run_id}_q{qi}'
            graphiti = make_graphiti(run_dir, database=group)
            await graphiti.build_indices_and_constraints()
            n_err = 0
            for si, (session, date) in enumerate(zip(q['haystack_sessions'], q['haystack_dates'], strict=True)):
                base = parse_date(date)
                users = [t for t in session if t['role'] == 'user']
                for mi, turn in enumerate(users):
                    t0 = time.time()
                    err = None
                    try:
                        await graphiti.add_episode(
                            name=f'q{qi}_s{si}_m{mi}', episode_body=f"user: {turn['content']}",
                            source=EpisodeType.message, source_description='LongMemEval user message',
                            reference_time=base + timedelta(minutes=mi), group_id=group,
                            entity_types=ENTITY_TYPES)
                    except Exception as e:  # a failed episode is a measured outcome; keep going
                        err = f'{type(e).__name__}: {e}'[:300]
                        n_err += 1
                    ep_log.write(json.dumps({'qi': qi, 'session': si, 'msg': mi, 'seconds': round(time.time() - t0, 2),
                                             'error': err}) + '\n')
                    ep_log.flush()
            await graphiti.close()
            done_log.write(json.dumps({'qi': qi, 'question_id': q['question_id'], 'episode_errors': n_err}) + '\n')
            done_log.flush()
            print(f'[{qi + 1}/{len(qs)}] {q["question_id"]} built ({n_err} errors) | {(time.time() - t_all) / 60:.1f} min',
                  flush=True)
    cfg = json.loads(cfg_path.read_text())
    cfg['finished_build'] = datetime.now(timezone.utc).isoformat()
    cfg_path.write_text(json.dumps(cfg, indent=1))


def compose(edges, nodes) -> str:
    def rng(e):
        return f"{e.valid_at if e.valid_at else 'date unknown'} - {e.invalid_at if e.invalid_at else 'present'}"
    facts = '\n'.join(f'  - {e.fact} ({rng(e)})' for e in edges)
    ents = '\n'.join(f'  - {n.name}: {n.summary}' for n in nodes)
    return f'FACTS:\n{facts}\n\nENTITIES:\n{ents}'


async def answer(args) -> None:
    run_dir = ROOT / 'results' / args.run_id
    qs = ku_questions()
    done = [json.loads(line) for line in (run_dir / 'questions_done.jsonl').read_text().splitlines()]
    llm = AsyncOpenAI(api_key='ollama', base_url=OLLAMA_URL)
    wide = COMBINED_HYBRID_SEARCH_RRF.model_copy(deep=True)
    wide.limit = 30
    narrow = COMBINED_HYBRID_SEARCH_RRF.model_copy(deep=True)
    narrow.limit = 10
    out = []
    for d in done:
        qi = d['qi']
        q = qs[qi]
        group = f'{args.run_id}_q{qi}'
        graphiti = make_graphiti(run_dir / 'answers', database=group)
        r10 = await graphiti.search_(q['question'], config=narrow, group_ids=[group])
        r30 = await graphiti.search_(q['question'], config=wide, group_ids=[group])
        rec = {'qi': qi, 'question_id': q['question_id'], 'question': q['question'], 'gold': q['answer'],
               'question_date': q['question_date']}
        for name, edges in (('all', r10.edges[:10]), ('valid_only', [e for e in r30.edges if e.invalid_at is None][:10])):
            ctx = compose(edges, r10.nodes[:10])
            resp = await llm.chat.completions.create(
                model=LLM_MODEL, temperature=0.0, reasoning_effort='none',
                messages=[{'role': 'system', 'content': ANSWER_SYSTEM},
                          {'role': 'user', 'content': ANSWER_USER.format(context=ctx, date=q['question_date'],
                                                                          question=q['question'])}])
            rec[f'prediction_{name}'] = resp.choices[0].message.content or ''
            rec[f'n_edges_{name}'] = len(edges)
            rec[f'n_invalid_edges_{name}'] = sum(e.invalid_at is not None for e in edges)
        out.append(rec)
        await graphiti.close()
        if len(out) % 10 == 0:
            print(f'answered {len(out)}/{len(done)}', flush=True)
    (run_dir / 'lme_answers.json').write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f'answers -> {run_dir / "lme_answers.json"} ({len(out)} questions)')


async def judge(args) -> None:
    run_dir = ROOT / 'results' / args.run_id
    recs = json.loads((run_dir / 'lme_answers.json').read_text())
    llm = AsyncOpenAI(api_key='ollama', base_url=OLLAMA_URL)
    for r in recs:
        tmpl = ABS_TEMPLATE if '_abs' in r['question_id'] else KU_TEMPLATE
        for name in ('all', 'valid_only'):
            resp = await llm.chat.completions.create(
                model=args.judge_model, temperature=0, max_tokens=10, reasoning_effort='none',
                messages=[{'role': 'user', 'content': tmpl.format(r['question'], r['gold'], r[f'prediction_{name}'])}])
            text = resp.choices[0].message.content or ''
            r[f'judge_{name}'] = text
            r[f'correct_{name}'] = 'yes' in text.lower()
    summary = {'run': args.run_id, 'judge_model': args.judge_model, 'n': len(recs),
               **{f'accuracy_{n}': round(sum(r[f'correct_{n}'] for r in recs) / len(recs), 3) for n in ('all', 'valid_only')}}
    (run_dir / 'lme_judged.json').write_text(json.dumps({'summary': summary, 'records': recs}, indent=1, ensure_ascii=False))
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['build', 'answer', 'judge'])
    p.add_argument('--run-id', required=True)
    p.add_argument('--limit', type=int, default=None)
    p.add_argument('--judge-model', default=os.environ.get('JUDGE_MODEL', LLM_MODEL))
    a = p.parse_args()
    asyncio.run({'build': build, 'answer': answer, 'judge': judge}[a.stage](a))
