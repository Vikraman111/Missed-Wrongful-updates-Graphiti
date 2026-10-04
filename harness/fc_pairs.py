"""Reconstruct old->new conflicting fact pairs from MemoryAgentBench FactConsolidation.

Facts are numbered one-line template sentences ("Thomas Kyd was born in the city of London.").
A counterfactual edit repeats the same subject + relation wording with a different object and a
higher serial number. We split each fact into (subject+relation prefix, object) at the last template
connector and group by prefix; a group of two facts is one old->new pair.

Usage: .venv/bin/python harness/fc_pairs.py [source]   (default source: factconsolidation_sh_6k)
Writes data/<source>_pairs.json
"""

import collections
import glob
import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent

# Longest connectors win when several match, because we keep the split that leaves the shortest object.
CONNECTORS = [
    ' is located in the continent of ',
    ' is located in the country of ',
    ' is located in the city of ',
    ' died in the city of ',
    ' was born in the city of ',
    ' worked in the city of ',
    ' plays the position of ',
    ' is married to ',
    ' is a citizen of ',
    ' was created in the country of ',
    ' is affiliated with the religion of ',
    ' is associated with the sport of ',
    ' was founded by ',
    ' was performed by ',
    ' was created by ',
    ' was developed by ',
    ' is famous for ',
    ' is employed by ',
    ' speaks the language of ',
    ' is ',
    ' of ',
]


def split_fact(text: str) -> tuple[str, str] | None:
    text = text.rstrip('.')
    best: tuple[int, str] | None = None
    for conn in CONNECTORS:
        k = text.rfind(conn)
        if k > 0 and (best is None or k + len(conn) > best[0] + len(best[1])):
            best = (k, conn)
    if best is None:
        return None
    k, conn = best
    return text[: k + len(conn)], text[k + len(conn) :]


def candidate_prefixes(text: str) -> list[str]:
    """Every (subject + relation) prefix ending at any occurrence of any connector."""
    text = text.rstrip('.')
    out = []
    for conn in CONNECTORS:
        start = 0
        while (k := text.find(conn, start)) > 0:
            out.append(text[: k + len(conn)])
            start = k + 1
    return out


def pair_by_shared_prefix(facts: list[tuple[int, str]]) -> dict[int, str]:
    """Assign each fact the longest candidate prefix it shares with exactly one other fact.

    The single 'last connector' split fails when the object itself contains a connector
    ("... educated is University of Southern California" splits at " of "), so its counterpart
    ("... educated is Trinity College Dublin") is not grouped with it. Considering every connector
    occurrence and keeping the longest prefix shared by exactly two facts fixes this.
    """
    by_prefix: dict[str, set[int]] = collections.defaultdict(set)
    cands = {s: candidate_prefixes(t) for s, t in facts}
    for s, ps in cands.items():
        for p in ps:
            by_prefix[p].add(s)
    text_of = dict(facts)

    def is_relation_remainder(serial: int, prefix: str) -> bool:
        # A prefix like "Vince McMahon is " can be shared by two DIFFERENT relations ("is married to …",
        # "is a citizen of …"). If what follows the prefix still starts with a relation phrase, the two
        # facts are not old/new values of one relation.
        rest = text_of[serial].rstrip('.')[len(prefix):].lower()
        return any(rest.startswith(c.strip() + ' ') for c in CONNECTORS if c.strip() not in ('is', 'of')) or \
            rest.startswith(('a citizen of ', 'married to ', 'famous for ', 'located in ', 'associated with ',
                             'affiliated with ', 'employed by '))

    chosen: dict[int, str] = {}
    for s, ps in cands.items():
        shared = [p for p in ps if len(by_prefix[p]) == 2
                  and not any(is_relation_remainder(o, p) for o in by_prefix[p])]
        if shared:
            chosen[s] = max(shared, key=len)
    # keep only mutual choices (both facts picked the same prefix)
    return {s: p for s, p in chosen.items() if all(chosen.get(o) == p for o in by_prefix[p])}


def load_source(source: str) -> pd.Series:
    path = glob.glob(str(ROOT / 'data/mab/data/Conflict_Resolution-*.parquet'))[0]
    df = pd.read_parquet(path)
    return df[df.metadata.apply(lambda m: m['source']) == source].iloc[0]


def build(source: str) -> dict:
    row = load_source(source)
    facts = [(int(i), t.strip()) for i, t in re.findall(r'^(\d+)\. (.*)$', row['context'], flags=re.M)]

    groups: dict[str, list[tuple[int, str]]] = collections.defaultdict(list)
    unsplit = []
    paired_prefix = pair_by_shared_prefix(facts)
    for serial, text in facts:
        if serial in paired_prefix:
            prefix = paired_prefix[serial]
            groups[prefix].append((serial, text.rstrip('.')[len(prefix):]))
            continue
        parts = split_fact(text)
        if parts is None:
            unsplit.append(serial)
        else:
            groups[parts[0]].append((serial, parts[1]))

    pairs = []
    for prefix, members in groups.items():
        if len(members) == 2:
            (old_serial, old_obj), (new_serial, new_obj) = sorted(members)
            pairs.append(
                {
                    'prefix': prefix,
                    'old_serial': old_serial,
                    'old_object': old_obj,
                    'new_serial': new_serial,
                    'new_object': new_obj,
                }
            )
    odd_groups = {p: m for p, m in groups.items() if len(m) > 2}

    answers = [list(a) for a in row['answers']]
    new_objects = {p['new_object'] for p in pairs}
    old_objects = {p['old_object'] for p in pairs}

    return {
        'source': source,
        'n_facts': len(facts),
        'facts': [
            {'serial': s, 'text': t, 'prefix': (split_fact(t) or ('', ''))[0], 'object': (split_fact(t) or ('', ''))[1]}
            for s, t in facts
        ],
        'pairs': pairs,
        'superseded_serials': sorted(p['old_serial'] for p in pairs),
        'unsplit_serials': unsplit,
        'groups_with_more_than_two': odd_groups,
        'questions': list(row['questions']),
        'answers': answers,
        'check': {
            'answers_matching_new_object': sum(any(a in new_objects for a in ans) for ans in answers),
            'answers_matching_old_object': sum(any(a in old_objects for a in ans) for ans in answers),
        },
    }


if __name__ == '__main__':
    source = sys.argv[1] if len(sys.argv) > 1 else 'factconsolidation_sh_6k'
    out = build(source)
    path = ROOT / 'data' / f'{source}_pairs.json'
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(
        f"{source}: {out['n_facts']} facts, {len(out['pairs'])} pairs, "
        f"{len(out['unsplit_serials'])} unsplit, {len(out['groups_with_more_than_two'])} groups >2, "
        f"answers->new {out['check']['answers_matching_new_object']}/100, "
        f"answers->old {out['check']['answers_matching_old_object']}/100 -> {path.name}"
    )
