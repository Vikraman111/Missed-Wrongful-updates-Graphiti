"""Build a Graphiti graph from FactConsolidation facts, one fact per episode, in serial order.

Options decompose MemoryAgentBench's Zep protocol into separate effects:
  --subset all        every fact (default)
  --subset mab_kept   only facts whose full text survives MAB's 4,096-token chunking + 9,998-char cut
  --time-mode serial  reference_time = BASE_TIME + serial minutes (default; every fact has its own time)
  --time-mode chunk   reference_time = BASE_TIME + MAB chunk index minutes (facts in one MAB chunk share
                      a time, as when a whole chunk is one episode)

Writes results/<run_id>/: config.json, episodes.jsonl (serial -> episode uuid, timing),
llm_calls.jsonl (every LLM call), edges.json (final graph edges).
Episodes are appended as they finish; --resume continues an interrupted run.

Usage:
  .venv/bin/python harness/run_build.py --run-id pilot_8b_6k [--source factconsolidation_sh_6k]
      [--subset all|mab_kept] [--time-mode serial|chunk] [--limit N] [--no-entity-types] [--resume]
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

from entity_types import ENTITY_TYPES
from graphiti_local import EMBED_MODEL, LLM_MODEL, dump_edges, make_graphiti

ROOT = Path(__file__).resolve().parent.parent
BASE_TIME = datetime(2024, 1, 1, tzinfo=timezone.utc)


async def main(args: argparse.Namespace) -> None:
    data = json.loads((ROOT / f'data/{args.source}_pairs.json').read_text())
    facts = data['facts']

    chunk_of: dict[int, int] = {}
    if args.subset == 'mab_kept' or args.time_mode == 'chunk':
        from mab_protocol import mab_episodes
        _, chunk_of = mab_episodes(args.source, facts, truncate=True)
    if args.subset == 'mab_kept':
        facts = [f for f in facts if f['serial'] in chunk_of]
    if args.limit:
        facts = facts[: args.limit]

    run_dir = ROOT / 'results' / args.run_id
    if (run_dir / 'episodes.jsonl').exists() and not args.resume:
        raise SystemExit(f'{run_dir} exists; choose a new --run-id or pass --resume')
    group = args.run_id.replace('-', '_')
    done: set[int] = set()
    if args.resume and (run_dir / 'episodes.jsonl').exists():
        done = {json.loads(line).get('serial', json.loads(line).get('chunk')) for line in (run_dir / 'episodes.jsonl').read_text().splitlines()}

    graphiti = make_graphiti(run_dir, database=group)
    await graphiti.build_indices_and_constraints()

    config_path = run_dir / 'config.json'
    config = json.loads(config_path.read_text()) if config_path.exists() else {
        'run_id': args.run_id,
        'protocol': 'mab_chunk_episodes' if args.protocol == 'mab_chunk' else 'one_fact_per_episode',
        'truncate': not args.no_truncate,
        'max_output_tokens': os.environ.get('MAX_OUTPUT_TOKENS', '2048'),
        'subset': args.subset,
        'time_mode': args.time_mode,
        'source': args.source,
        'n_facts': len(facts),
        'entity_types': not args.no_entity_types,
        'llm_model': LLM_MODEL,
        'embed_model': EMBED_MODEL,
        'graphiti_core': version('graphiti-core'),
        'graphiti_patch': os.environ.get('GRAPHITI_PATCH', 'none'),  # e.g. pr1729, pr1940, both
        'python': sys.executable,
        'host': os.uname().nodename,
        'gpu': os.popen('nvidia-smi --query-gpu=name --format=csv,noheader -i '
                        + os.environ.get('CUDA_VISIBLE_DEVICES', '0').split(',')[0] + ' 2>/dev/null').read().strip(),
        'llm_url': os.environ.get('OLLAMA_URL', 'http://localhost:11434/v1'),
        'semaphore_limit': os.environ.get('SEMAPHORE_LIMIT', '10 (default)'),
        'base_time': BASE_TIME.isoformat(),
        'started': datetime.now(timezone.utc).isoformat(),
    }
    if done:
        config.setdefault('resumed', []).append({'at': datetime.now(timezone.utc).isoformat(), 'already_done': len(done)})
    config_path.write_text(json.dumps(config, indent=1))

    def ref_time(serial: int) -> datetime:
        if args.time_mode == 'chunk':
            return BASE_TIME + timedelta(minutes=chunk_of[serial])
        return BASE_TIME + timedelta(minutes=serial)

    start_all = time.time()
    if args.protocol == 'mab_chunk':
        # Exact MemoryAgentBench protocol: each 4,096-token chunk (wrapped in the FC memorize template,
        # cut at 9,998 chars unless --no-truncate) is ONE episode; chunk i gets BASE_TIME + i minutes.
        from mab_protocol import mab_episodes
        contents, kept = mab_episodes(args.source, data['facts'], truncate=not args.no_truncate)
        with (run_dir / 'episodes.jsonl').open('a') as ep_log:
            for i, content in enumerate(contents):
                if i in done:
                    continue
                start = time.time()
                error = None
                episode_uuid = None
                t = BASE_TIME + timedelta(minutes=i)
                try:
                    result = await graphiti.add_episode(
                        name=f'chunk_{i}', episode_body=content, source=EpisodeType.text,
                        source_description='FactConsolidation chunk (MAB protocol)',
                        reference_time=t, group_id=group,
                        entity_types=None if args.no_entity_types else ENTITY_TYPES,
                    )
                    episode_uuid = result.episode.uuid
                except Exception as e:
                    error = f'{type(e).__name__}: {e}'[:500]
                ep_log.write(json.dumps({'chunk': i, 'serials': sorted(s for s, c in kept.items() if c == i),
                                         'chars': len(content), 'episode_uuid': episode_uuid,
                                         'reference_time': t.isoformat(),
                                         'seconds': round(time.time() - start, 2), 'error': error}) + '\n')
                ep_log.flush()
                print(f'chunk {i + 1}/{len(contents)} ({len(content)} chars) '
                      f'{"ERROR " + error if error else "ok"} in {(time.time() - start) / 60:.1f} min', flush=True)
        facts = []  # skip the per-fact loop below
    todo = [f for f in facts if f['serial'] not in done]
    with (run_dir / 'episodes.jsonl').open('a') as ep_log:
        for i, fact in enumerate(todo):
            start = time.time()
            error = None
            episode_uuid = None
            try:
                result = await graphiti.add_episode(
                    name=f"fact_{fact['serial']}",
                    episode_body=fact['text'],
                    source=EpisodeType.text,
                    source_description='FactConsolidation fact',
                    reference_time=ref_time(fact['serial']),
                    group_id=group,
                    entity_types=None if args.no_entity_types else ENTITY_TYPES,
                )
                episode_uuid = result.episode.uuid
            except Exception as e:  # keep going; a failed episode is itself a measured outcome
                error = f'{type(e).__name__}: {e}'[:500]
            ep_log.write(json.dumps({'serial': fact['serial'], 'episode_uuid': episode_uuid,
                                     'reference_time': ref_time(fact['serial']).isoformat(),
                                     'seconds': round(time.time() - start, 2), 'error': error}) + '\n')
            ep_log.flush()
            if i % 25 == 0 or error:
                elapsed = time.time() - start_all
                print(f'[{len(done) + i + 1}/{len(facts)}] serial {fact["serial"]} '
                      f'{"ERROR " + error if error else "ok"} | elapsed {elapsed / 60:.1f} min', flush=True)

    edges = await dump_edges(graphiti)
    (run_dir / 'edges.json').write_text(json.dumps(edges, indent=1, default=str))
    config['finished'] = datetime.now(timezone.utc).isoformat()
    config['wall_minutes_this_session'] = round((time.time() - start_all) / 60, 1)
    config_path.write_text(json.dumps(config, indent=1))
    print(f'done: {len(edges)} edges, {config["wall_minutes_this_session"]} min -> {run_dir.relative_to(ROOT)}')
    await graphiti.close()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--run-id', required=True)
    p.add_argument('--source', default='factconsolidation_sh_6k')
    p.add_argument('--subset', choices=['all', 'mab_kept'], default='all')
    p.add_argument('--time-mode', choices=['serial', 'chunk'], default='serial')
    p.add_argument('--limit', type=int, default=None)
    p.add_argument('--no-entity-types', action='store_true')
    p.add_argument('--resume', action='store_true')
    p.add_argument('--protocol', choices=['fact', 'mab_chunk'], default='fact')
    p.add_argument('--no-truncate', action='store_true', help='mab_chunk: send whole chunks (no 9,998-char cut)')
    asyncio.run(main(p.parse_args()))
