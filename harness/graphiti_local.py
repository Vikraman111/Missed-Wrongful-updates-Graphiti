"""Fully local Graphiti: FalkorDB (docker, port 6380) + Ollama LLM and embeddings.

Every LLM call is appended to <run_dir>/llm_calls.jsonl with its prompt name, latency, token usage,
whether the output parsed, and the raw output. Raw outputs are the evidence for the step attribution.
"""

import contextvars
import json
import os
import subprocess
import time
from urllib.parse import urlparse
from pathlib import Path
from typing import Any

os.environ.setdefault('GRAPHITI_TELEMETRY_ENABLED', 'false')

from graphiti_core import Graphiti  # noqa: E402
from graphiti_core.cross_encoder.openai_reranker_client import OpenAIRerankerClient  # noqa: E402
from graphiti_core.driver.falkordb_driver import FalkorDriver  # noqa: E402
from graphiti_core.embedder.openai import OpenAIEmbedder, OpenAIEmbedderConfig  # noqa: E402
from graphiti_core.llm_client.config import LLMConfig, ModelSize  # noqa: E402
from graphiti_core.llm_client.openai_generic_client import OpenAIGenericClient  # noqa: E402
from graphiti_core.prompts.models import Message  # noqa: E402
from openai import APITimeoutError, AsyncOpenAI  # noqa: E402

OLLAMA_URL = os.environ.get('OLLAMA_URL', 'http://localhost:11434/v1')
FALKOR_PORT = int(os.environ.get('FALKOR_PORT', '6380'))
LLM_MODEL = os.environ.get('LLM_MODEL', 'qwen3-8b-12k')
EMBED_MODEL = os.environ.get('EMBED_MODEL', 'nomic-embed-text')
EMBED_DIM = int(os.environ.get('EMBED_DIM', '768'))
# Runaway guard (decision D11): Qwen3-8B under constrained decoding can loop inside a JSON array
# (e.g. "episode_indices": [0, 1, 2, ... 759 ...]) until the token limit. One-fact episodes never need
# more than a few hundred output tokens, so output is capped, and Graphiti's automatic retries of a
# failed call use a slightly higher temperature so they do not reproduce the same loop.
MAX_OUTPUT_TOKENS = int(os.environ.get('MAX_OUTPUT_TOKENS', '2048'))
RETRY_TEMPERATURE = float(os.environ.get('RETRY_TEMPERATURE', '0.4'))
# Hang guard (decision D22): Ollama 0.34.4's runner wedged once mid-run (requests hung 10 min, then 500,
# GPU idle). Every call gets a client timeout; on timeout the model is unloaded (`ollama stop`) so the next
# request starts a fresh runner, and the call is retried once.
LLM_TIMEOUT_S = float(os.environ.get('LLM_TIMEOUT_S', '300'))

_prompt_name: contextvars.ContextVar[str | None] = contextvars.ContextVar('prompt_name', default=None)


class LoggingLLMClient(OpenAIGenericClient):
    """OpenAIGenericClient that disables Qwen3 thinking and logs every call as JSONL."""

    def __init__(self, log_path: Path, **kwargs: Any):
        super().__init__(**kwargs)
        self.client = AsyncOpenAI(api_key=self.config.api_key, base_url=self.config.base_url,
                                  timeout=LLM_TIMEOUT_S, max_retries=0)
        self.log_path = log_path
        self._attempts: dict[int, int] = {}  # (messages id, prompt) -> attempts so far; tenacity retries reuse the list

    async def generate_response(self, messages, response_model=None, max_tokens=None,
                                model_size=ModelSize.medium, group_id=None, prompt_name=None,
                                **kwargs):
        token = _prompt_name.set(prompt_name)
        try:
            return await super().generate_response(
                messages, response_model, max_tokens, model_size, group_id, prompt_name, **kwargs
            )
        finally:
            _prompt_name.reset(token)

    async def _generate_response(self, messages: list[Message], response_model=None,
                                 max_tokens: int = 16384, model_size=ModelSize.medium):
        openai_messages = []
        for m in messages:
            m.content = self._clean_input(m.content)
            if m.role in ('user', 'system'):
                openai_messages.append({'role': m.role, 'content': m.content})

        key = hash((id(messages), messages[-1].content[:500]))
        attempt = self._attempts.get(key, 0)
        self._attempts[key] = attempt + 1
        temperature = self.temperature if attempt == 0 else RETRY_TEMPERATURE
        record: dict[str, Any] = {
            'ts': time.time(),
            'prompt_name': _prompt_name.get(),
            'model': self.model,
            'response_model': getattr(response_model, '__name__', None),
            'prompt_chars': sum(len(m['content']) for m in openai_messages),
            'attempt': attempt,
            'temperature': temperature,
        }
        start = time.time()
        try:
            for hang_try in range(2):
                try:
                    response = await self.client.chat.completions.create(
                        model=self.model,
                        messages=openai_messages,
                        temperature=temperature,
                        max_tokens=min(max_tokens, MAX_OUTPUT_TOKENS),
                        response_format=self._build_response_format(response_model),
                        reasoning_effort='none',  # disables Qwen3 thinking on Ollama's OpenAI endpoint
                    )
                    break
                except APITimeoutError:
                    record.setdefault('timeouts', 0)
                    record['timeouts'] += 1
                    if hang_try == 1:
                        raise
                    host = urlparse(str(self.config.base_url))
                    subprocess.run(['ollama', 'stop', self.model], timeout=120, capture_output=True,
                                   env={**os.environ, 'OLLAMA_HOST': f'{host.hostname}:{host.port}'})
            raw = response.choices[0].message.content or ''
            record.update(
                latency_s=round(time.time() - start, 3),
                prompt_tokens=getattr(response.usage, 'prompt_tokens', None),
                completion_tokens=getattr(response.usage, 'completion_tokens', None),
                finish_reason=response.choices[0].finish_reason,
                raw=raw[:4000],
            )
            parsed = json.loads(self._strip_code_fences(raw))
            record['parsed_ok'] = True
            record['messages'] = openai_messages  # full prompt kept for step attribution
            self._attempts.pop(key, None)
            return parsed
        except Exception as e:
            record.update(parsed_ok=False, error=f'{type(e).__name__}: {e}'[:500])
            raise
        finally:
            with self.log_path.open('a') as f:
                f.write(json.dumps(record, default=str, ensure_ascii=False) + '\n')


def make_graphiti(run_dir: Path, database: str) -> Graphiti:
    run_dir.mkdir(parents=True, exist_ok=True)
    llm_config = LLMConfig(api_key='ollama', model=LLM_MODEL, small_model=LLM_MODEL,
                           base_url=OLLAMA_URL, temperature=0.0)
    llm = LoggingLLMClient(log_path=run_dir / 'llm_calls.jsonl', config=llm_config,
                           structured_output_mode='json_schema')
    embedder = OpenAIEmbedder(OpenAIEmbedderConfig(api_key='ollama', base_url=OLLAMA_URL,
                                                   embedding_model=EMBED_MODEL, embedding_dim=EMBED_DIM))
    # Only used by cross-encoder search recipes, which this study does not use; pointed at Ollama
    # so nothing ever calls OpenAI.
    reranker = OpenAIRerankerClient(config=llm_config)
    driver = FalkorDriver(host='localhost', port=FALKOR_PORT, database=database)
    return Graphiti(graph_driver=driver, llm_client=llm, embedder=embedder, cross_encoder=reranker)


async def dump_edges(graphiti: Graphiti) -> list[dict]:
    records, _, _ = await graphiti.driver.execute_query(
        """
        MATCH (s:Entity)-[e:RELATES_TO]->(t:Entity)
        RETURN e.uuid AS uuid, s.name AS source, t.name AS target, e.name AS relation, e.fact AS fact,
               e.valid_at AS valid_at, e.invalid_at AS invalid_at, e.expired_at AS expired_at,
               e.episodes AS episodes
        """
    )
    return [dict(r) for r in records]
