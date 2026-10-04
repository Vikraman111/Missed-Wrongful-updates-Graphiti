"""Score a build: extraction coverage, missed updates with step attribution, wrongful invalidations.

Edge -> fact matching: an edge represents fact f if f's object string appears in the edge's fact text
or endpoint names, and token overlap (Jaccard) between the edge fact and f's text is the highest
among such facts (minimum 0.3). Every edge is matched against all facts, so facts re-extracted from
previous-episode context are still attributed correctly.

Missed-update attribution for a pair (old -> new) with both facts extracted and the old edge still valid:
  no_candidates     : no resolve_edge LLM call for the new edge (Graphiti found no candidates at all)
  not_in_candidates : the resolve_edge call for the new edge did not include the old edge
  llm_no_flag       : the old edge was a candidate but the LLM did not list it in contradicted_facts
  timestamp_rule    : the LLM flagged it, but resolve_edge_contradictions skipped it
                      (a valid_at missing, or old valid_at not strictly earlier)
  other             : none of the above explains it

Usage: .venv/bin/python harness/score.py results/<run_id> [--source factconsolidation_sh_6k]
"""

import argparse
import ast
import collections
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE_TIME = datetime(2024, 1, 1, tzinfo=timezone.utc)


def norm(s: str) -> str:
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', (s or '').lower())).strip()


def jaccard(a: str, b: str) -> float:
    ta, tb = set(norm(a).split()), set(norm(b).split())
    return len(ta & tb) / len(ta | tb) if ta | tb else 0.0


def parse_dt(v):
    if v in (None, '', 'None'):
        return None
    try:
        return datetime.fromisoformat(str(v).replace('Z', '+00:00'))
    except ValueError:
        return None


def match_edges(edges: list[dict], facts: list[dict]) -> dict[str, int]:
    edge_to_serial = {}
    for e in edges:
        haystack = norm(f"{e['fact']} {e['source']} {e['target']}")
        best, best_score = None, 0.3
        for f in facts:
            obj = norm(f['object'])
            if obj and f' {obj} ' in f' {haystack} ':
                score = jaccard(e['fact'], f['text'])
                if score > best_score:
                    best, best_score = f['serial'], score
        if best is not None:
            edge_to_serial[e['uuid']] = best
    return edge_to_serial


def parse_list_block(text: str, tag: str) -> list[dict]:
    m = re.search(rf'<{tag}>\s*(.*?)\s*</{tag}>', text, flags=re.S)
    if not m:
        return []
    try:
        return ast.literal_eval(m.group(1))
    except (ValueError, SyntaxError):
        return []


def resolve_calls(calls: list[dict]) -> list[dict]:
    out = []
    for c in calls:
        if c.get('prompt_name') != 'dedupe_edges.resolve_edge' or not c.get('parsed_ok'):
            continue
        user = next((m['content'] for m in c.get('messages', []) if m['role'] == 'user'), '')
        new_fact = re.search(r'<NEW FACT>\s*(.*?)\s*</NEW FACT>', user, flags=re.S)
        try:
            raw = json.loads(c['raw'])
        except json.JSONDecodeError:
            raw = {}
        out.append({
            'new_fact': new_fact.group(1) if new_fact else '',
            'candidates': parse_list_block(user, 'EXISTING FACTS') + parse_list_block(user, 'FACT INVALIDATION CANDIDATES'),
            'contradicted': raw.get('contradicted_facts', []),
            'duplicates': raw.get('duplicate_facts', []),
        })
    return out


def find_call_for(fact: dict, calls: list[dict]) -> dict | None:
    obj = norm(fact['object'])
    best, best_score = None, 0.3
    for c in calls:
        if obj and f' {obj} ' in f" {norm(c['new_fact'])} ":
            s = jaccard(c['new_fact'], fact['text'])
            if s > best_score:
                best, best_score = c, s
    return best


def main(run_dir: Path, source: str) -> dict:
    data = json.loads((ROOT / f'data/{source}_pairs.json').read_text())
    episodes = [json.loads(line) for line in (run_dir / 'episodes.jsonl').read_text().splitlines()]
    # Fact episodes have 'serial'; MAB chunk episodes list the facts they contain in 'serials'.
    ingested = set()
    for e in episodes:
        if 'serials' in e:
            ingested.update(e['serials'] if not e.get('error') else [])
        else:
            ingested.add(e['serial'])
    facts = [f for f in data['facts'] if f['serial'] in ingested]
    by_serial = {f['serial']: f for f in facts}
    edges = json.loads((run_dir / 'edges.json').read_text())
    calls = [json.loads(line) for line in (run_dir / 'llm_calls.jsonl').read_text().splitlines()]
    rcalls = resolve_calls(calls)

    edge_to_serial = match_edges(edges, facts)
    edges_by_serial = collections.defaultdict(list)
    for e in edges:
        if e['uuid'] in edge_to_serial:
            edges_by_serial[edge_to_serial[e['uuid']]].append(e)

    def is_invalid(e):
        return e['invalid_at'] not in (None, '', 'None')

    pairs = [p for p in data['pairs'] if p['old_serial'] in ingested and p['new_serial'] in ingested]
    superseded = {p['old_serial'] for p in pairs}

    # Extraction coverage
    extracted = {s for s in by_serial if edges_by_serial.get(s)}

    # Timestamps: does the edge's valid_at equal its own fact's reference time?
    ref_time = {}
    for e in episodes:
        if e.get('reference_time'):
            for s_ in (e['serials'] if 'serials' in e else [e['serial']]):
                ref_time[s_] = parse_dt(e['reference_time'])
    ts = collections.Counter()
    for s, es in edges_by_serial.items():
        own = ref_time.get(s) or BASE_TIME + timedelta(minutes=s)
        for e in es:
            v = parse_dt(e['valid_at'])
            ts['null' if v is None else 'own_reference_time' if v == own else 'other_time'] += 1

    # Pair outcomes with step attribution
    outcomes = collections.Counter()
    details = []
    for p in pairs:
        old_f, new_f = by_serial[p['old_serial']], by_serial[p['new_serial']]
        old_es, new_es = edges_by_serial.get(p['old_serial'], []), edges_by_serial.get(p['new_serial'], [])
        if not old_es and not new_es:
            o = 'neither_extracted'
        elif not old_es:
            o = 'old_not_extracted'
        elif not new_es:
            o = 'new_not_extracted'
        elif all(is_invalid(e) for e in old_es):
            # Right reason only if the old edge was closed at the new fact's own reference time.
            new_t = ref_time.get(p['new_serial']) or BASE_TIME + timedelta(minutes=p['new_serial'])
            o = 'caught' if any(parse_dt(e['invalid_at']) == new_t for e in old_es) else 'caught_by_other_fact'
        else:
            call = find_call_for(new_f, rcalls)
            if call is None:
                o = 'missed:no_candidates'
            else:
                idxs = [c['idx'] for c in call['candidates'] if jaccard(c['fact'], old_f['text']) >= 0.5
                        and f" {norm(old_f['object'])} " in f" {norm(c['fact'])} "]
                if not idxs:
                    o = 'missed:not_in_candidates'
                elif not set(idxs) & set(call['contradicted']):
                    o = 'missed:llm_no_flag'
                else:
                    ov = [parse_dt(e['valid_at']) for e in old_es]
                    nv = [parse_dt(e['valid_at']) for e in new_es]
                    blocked = any(v is None for v in ov + nv) or not all(o_ < n_ for o_ in ov for n_ in nv)
                    o = 'missed:timestamp_rule' if blocked else 'missed:other'
        outcomes[o] += 1
        details.append({'old': p['old_serial'], 'new': p['new_serial'], 'outcome': o})

    # New fact wrongly invalidated (should stay valid)
    new_wrongly_invalid = sum(
        1 for p in pairs if edges_by_serial.get(p['new_serial'])
        and all(is_invalid(e) for e in edges_by_serial[p['new_serial']])
    )

    # Wrongful invalidation among facts that should stay valid
    keep_valid = [s for s in extracted if s not in superseded]
    wrongful = [s for s in keep_valid if all(is_invalid(e) for e in edges_by_serial[s])]

    # Who killed each wrongly invalidated fact? Killer = fact(s) whose reference time equals invalid_at.
    serials_at: dict = collections.defaultdict(list)
    for s, t in ref_time.items():
        serials_at[t].append(s)
    killer_kind = collections.Counter()
    wrongful_details = []
    for s in wrongful:
        e = edges_by_serial[s][0]
        killers = [k for k in serials_at.get(parse_dt(e['invalid_at']), []) if k != s]
        victim_nodes = {norm(e['source']), norm(e['target'])}
        killer_nodes = {norm(n) for k in killers for ke in edges_by_serial.get(k, []) for n in (ke['source'], ke['target'])}
        if len(killers) != 1:
            kind = 'killer_ambiguous' if killers else 'killer_unknown'
        elif victim_nodes & killer_nodes:
            kind = 'shares_entity'
        else:
            kind = 'no_shared_entity'
        killer_kind[kind] += 1
        wrongful_details.append({'victim': s, 'killers': killers, 'kind': kind})

    both_extracted = sum(v for k, v in outcomes.items() if k.startswith('caught') or k.startswith('missed'))
    missed = sum(v for k, v in outcomes.items() if k.startswith('missed'))
    summary = {
        'run': run_dir.name,
        'facts_ingested': len(facts),
        'episode_errors': sum(1 for e in episodes if e['error']),
        'edges': len(edges),
        'edges_matched_to_facts': len(edge_to_serial),
        'facts_extracted': len(extracted),
        'extraction_rate': round(len(extracted) / len(facts), 3) if facts else None,
        'pairs': len(pairs),
        'pair_outcomes': dict(outcomes),
        'missed_update_rate_given_both_extracted': round(missed / both_extracted, 3) if both_extracted else None,
        'new_fact_wrongly_invalidated': new_wrongly_invalid,
        'facts_that_should_stay_valid_extracted': len(keep_valid),
        'wrongful_invalidations': len(wrongful),
        'wrongful_invalidation_rate': round(len(wrongful) / len(keep_valid), 3) if keep_valid else None,
        'wrongful_killer_kind': dict(killer_kind),
        'edge_valid_at': dict(ts),
        'llm_calls': len(calls),
        'llm_parse_failures': sum(1 for c in calls if not c.get('parsed_ok')),
        'wrongful_serials': sorted(wrongful),
    }
    (run_dir / 'score.json').write_text(json.dumps({'summary': summary, 'pairs': details, 'wrongful': wrongful_details}, indent=1))
    return summary


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('run_dir', type=Path)
    p.add_argument('--source', default='factconsolidation_sh_6k')
    a = p.parse_args()
    print(json.dumps(main(a.run_dir, a.source), indent=1))
