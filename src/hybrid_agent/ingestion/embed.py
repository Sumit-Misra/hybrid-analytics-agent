"""Embedding client.

Batched because 308 individual requests would be two orders of magnitude
slower than four batched ones, and would burn rate-limit headroom for no
benefit.
"""

from __future__ import annotations

import logging
import time

import tiktoken
from openai import OpenAI

from hybrid_agent.config import get_settings

BATCH_SIZE = 100
MAX_RETRIES = 4

logger = logging.getLogger(__name__)

_encoding = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(_encoding.encode(text))


def embed_texts(texts: list[str]) -> tuple[list[list[float]], int]:
    """Return embeddings in input order, plus total tokens billed."""
    settings = get_settings()
    client = OpenAI(api_key=settings.openai_api_key)

    vectors: list[list[float]] = []
    total_tokens = 0

    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start : start + BATCH_SIZE]

        for attempt in range(MAX_RETRIES):
            try:
                response = client.embeddings.create(
                    model=settings.openai_embedding_model,
                    input=batch,
                )
                break
            except Exception:
                if attempt == MAX_RETRIES - 1:
                    raise
                time.sleep(2**attempt)

        # The API returns results indexed; sort rather than assume order.
        ordered = sorted(response.data, key=lambda item: item.index)
        vectors.extend(item.embedding for item in ordered)
        total_tokens += response.usage.total_tokens

        # Logged rather than printed: this runs inside the API server
        # too, where print bypasses the log formatter.
        logger.debug("embedded %d/%d", start + len(batch), len(texts))

    return vectors, total_tokens
