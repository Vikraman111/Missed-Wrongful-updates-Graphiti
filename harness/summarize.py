"""Collect every scored run into one table (results/summary.md and results/summary.csv).

Proportions get 95% Wilson score intervals (counts are small; Wilson behaves well near 0 and 1).
QA accuracy is over the 100 FactConsolidation questions; missed-update rate over pairs with both sides
extracted; wrongful-invalidation rate over extracted facts that should stay valid; extraction rate over
ingested facts.

Usage: .venv/bin/python harness/summarize.py
"""

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    if n == 0:
        return float('nan'), float('nan'), float('nan')
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return p, max(0.0, centre - half), min(1.0, centre + half)


def fmt(k: int, n: int) -> str:
    p, lo, hi = wilson(k, n)
    return '—' if n == 0 else f'{100 * p:.1f}% [{100 * lo:.0f}–{100 * hi:.0f}] ({k}/{n})'


def describe(cfg: dict) -> str:
    if cfg.get('protocol') == 'mab_chunk_episodes':
        proto = 'MAB chunks' + ('' if cfg.get('truncate', True) else ' (untruncated)')
    else:
        proto = 'fact/episode'
        if cfg.get('subset') == 'mab_kept':
            proto += ', MAB-kept facts'
        if cfg.get('time_mode') == 'chunk':
            proto += ', shared chunk times'
    patch = cfg.get('graphiti_patch', 'none')
    where = 'Kaggle T4' if 'T4' in (cfg.get('gpu') or '') else 'laptop'
    return f"{cfg.get('llm_model', '?')} · {proto} · patch={patch} · {where}"


def main() -> None:
    rows = []
    for score_path in sorted(ROOT.glob('results/*/score.json')):
        run_dir = score_path.parent
        if run_dir.name.startswith(('test', 'smoke', 'kg_smoke', 'tmp')):
            continue
        s = json.loads(score_path.read_text())['summary']
        cfg = json.loads((run_dir / 'config.json').read_text())
        outcomes = s['pair_outcomes']
        caught = outcomes.get('caught', 0)
        other = outcomes.get('caught_by_other_fact', 0)
        missed = sum(v for k, v in outcomes.items() if k.startswith('missed'))
        both = caught + other + missed
        row = {
            'run': run_dir.name,
            'setup': describe(cfg),
            'extraction': fmt(s['facts_extracted'], s['facts_ingested']),
            'caught_right_fact': fmt(caught, both),
            'missed_update': fmt(missed, both),
            'wrongful_invalidation': fmt(s['wrongful_invalidations'], s['facts_that_should_stay_valid_extracted']),
            'episode_errors': s['episode_errors'],
        }
        ans = run_dir / 'answers' / 'answers.json'
        if ans.exists():
            a = json.loads(ans.read_text())
            for key in ('all', 'valid_only'):
                k = sum(r['correct'] for r in a[key])
                row[f'qa_{key}'] = fmt(k, len(a[key]))
        rows.append(row)

    for b in sorted(ROOT.glob('results/*/baselines.json')):
        d = json.loads(b.read_text())
        for key in ('full_context', 'bm25_facts'):
            k = sum(r['correct'] for r in d[key])
            rows.append({'run': f'{b.parent.name}:{key}', 'setup': f"{d['summary']['answer_model']} · answer-only {key}",
                         'qa_all': fmt(k, len(d[key]))})

    cols = ['run', 'setup', 'extraction', 'caught_right_fact', 'missed_update', 'wrongful_invalidation',
            'qa_all', 'qa_valid_only', 'episode_errors']
    with (ROOT / 'results' / 'summary.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, '') for c in cols})
    lines = ['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)]
    lines += ['| ' + ' | '.join(str(r.get(c, '')) for c in cols) + ' |' for r in rows]
    (ROOT / 'results' / 'summary.md').write_text(
        '# All runs (95% Wilson intervals in brackets)\n\n' + '\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
