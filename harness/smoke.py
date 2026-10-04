"""Smoke test: ingest a handful of FactConsolidation facts (including two old->new pairs), one fact per
episode with increasing timestamps, then print every edge with its validity window.

Usage: .venv/bin/python harness/smoke.py
"""

import asyncio
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from graphiti_core.nodes import EpisodeType

import os

from entity_types import ENTITY_TYPES
from graphiti_local import dump_edges, make_graphiti

ROOT = Path(__file__).resolve().parent.parent
BASE_TIME = datetime(2024, 1, 1, tzinfo=timezone.utc)
# Pairs (0 -> 306 Thomas Kyd) and (3 -> 36 Hines Ward), plus unrelated facts as distractors.
SERIALS = [0, 1, 2, 3, 4, 5, 6, 36, 306]


async def main() -> None:
    data = json.loads((ROOT / 'data/factconsolidation_sh_6k_pairs.json').read_text())
    text = {f['serial']: f['text'] for f in data['facts']}
    run_dir = ROOT / 'results' / f'smoke_{time.strftime("%Y%m%d_%H%M%S")}'
    graphiti = make_graphiti(run_dir, database=run_dir.name)
    await graphiti.build_indices_and_constraints()

    timings = []
    for serial in SERIALS:
        start = time.time()
        await graphiti.add_episode(
            name=f'fact_{serial}',
            episode_body=text[serial],
            source=EpisodeType.text,
            source_description='FactConsolidation fact',
            reference_time=BASE_TIME + timedelta(minutes=serial),
            group_id=run_dir.name,  # FalkorDB stores each group in its own graph
            entity_types=ENTITY_TYPES if os.environ.get('ENTITY_TYPES') == '1' else None,
        )
        timings.append(round(time.time() - start, 1))
        print(f'fact {serial:>3} ingested in {timings[-1]:>5}s: {text[serial]}')

    edges = await dump_edges(graphiti)
    (run_dir / 'edges.json').write_text(json.dumps(edges, indent=1, default=str))
    print(f'\n{len(edges)} edges:')
    for e in sorted(edges, key=lambda e: str(e['valid_at'])):
        state = 'INVALID' if e['invalid_at'] else 'valid  '
        print(f"  [{state}] {e['fact']}  (valid {e['valid_at']} -> {e['invalid_at']})")

    calls = [json.loads(line) for line in (run_dir / 'llm_calls.jsonl').read_text().splitlines()]
    failed = [c for c in calls if not c.get('parsed_ok')]
    print(f'\nLLM calls: {len(calls)}, failed to parse: {len(failed)}, '
          f'mean latency {sum(c.get("latency_s", 0) for c in calls) / len(calls):.1f}s, '
          f'max prompt tokens {max(c.get("prompt_tokens") or 0 for c in calls)}')
    print(f'seconds per fact: {timings}  -> logs in {run_dir.relative_to(ROOT)}')
    await graphiti.close()


if __name__ == '__main__':
    asyncio.run(main())
