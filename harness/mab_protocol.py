"""Simulate MemoryAgentBench's Zep ingestion protocol on a FactConsolidation context.

MAB (external/MemoryAgentBench @ 5380260) splits the context into 4,096-token chunks with
`chunk_text_into_sentences`, wraps each chunk in the FC memorize template, and sends it to Zep Cloud with
`data=content[:9998]` (agent.py::_handle_zep_agent). This module reproduces that and reports, for every
fact, whether its full text survived and which chunk (= episode, = timestamp) it was in.
"""

import glob
import os
import sys
import time
from pathlib import Path

import nltk
import pandas as pd
import tiktoken

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'external/MemoryAgentBench'))
from utils.templates import BASE_TEMPLATES  # noqa: E402

os.environ.setdefault('NLTK_DATA', str(ROOT / '.venv/nltk_data'))
nltk.data.path.insert(0, os.environ['NLTK_DATA'])

MAB_CHUNK_TOKENS = 4096
ZEP_CHAR_LIMIT = 9998


def chunk_text_into_sentences(text: str, model_name: str = 'gpt-4o-mini', chunk_size: int = 4096) -> list[str]:
    """Verbatim logic of MAB utils/eval_other_utils.py::chunk_text_into_sentences."""
    encoding = tiktoken.encoding_for_model(model_name)
    chunks, current, count = [], [], 0
    for sentence in nltk.sent_tokenize(text):
        n = len(encoding.encode(sentence, allowed_special={'<|endoftext|>'}))
        if count + n > chunk_size:
            chunks.append(' '.join(current))
            current, count = [sentence], n
        else:
            current.append(sentence)
            count += n
    if current:
        chunks.append(' '.join(current))
    return chunks


def mab_episodes(source: str, facts: list[dict], truncate: bool = True) -> tuple[list[str], dict[int, int]]:
    """Return (episode contents as MAB would send them, {serial: chunk index} for facts that survive)."""
    path = glob.glob(str(ROOT / 'data/mab/data/Conflict_Resolution-*.parquet'))[0]
    df = pd.read_parquet(path)
    context = df[df.metadata.apply(lambda m: m['source']) == source].iloc[0]['context']
    template = BASE_TEMPLATES['factconsolidation']['memorize']
    contents, kept = [], {}
    for i, chunk in enumerate(chunk_text_into_sentences(context, chunk_size=MAB_CHUNK_TOKENS)):
        content = template.format(context=chunk, time_stamp=time.strftime('%Y-%m-%d %H:%M:%S'))
        if truncate:
            content = content[:ZEP_CHAR_LIMIT]
        contents.append(content)
        for f in facts:
            if f['serial'] not in kept and f"{f['serial']}. {f['text']}" in content:
                kept[f['serial']] = i
    return contents, kept
