"""Retrieval over the document corpus.

Strategy measured in Session 3, recorded in docs/retrieval_notes.md:
dense vector search, pre-filtered by rail when the question names one.
Reciprocal rank fusion with lexical search was tried and rejected because
it degraded a strong dense ranking.

Rail and code extraction is regex rather than an LLM call. The input space
is five rails and a known code list, so a lookup is faster, free, and more
reliable than asking a model to classify into an enum.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

import psycopg
from pgvector.psycopg import register_vector

from hybrid_agent.config import get_settings
from hybrid_agent.ingestion.embed import embed_texts

DEFAULT_TOP_K = 6

RAIL_ALIASES = {
    "UPI": ("upi", "unified payments", "unified payment"),
    "CARD": ("card", "cards", "credit card", "debit card", "visa",
             "mastercard", "iso 8583", "iso8583"),
    "IMPS": ("imps", "immediate payment"),
    "NEFT": ("neft", "national electronic"),
    "RTGS": ("rtgs", "real time gross", "real-time gross"),
}

CODE_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]?[A-Z0-9]{1,3})(?![A-Za-z0-9])")


@dataclass
class RetrievedChunk:
    chunk_id: int
    content: str
    rail: str | None
    response_code: str | None
    is_code_card: bool
    provenance: str
    title: str
    source_name: str
    source_url: str | None
    distance: float | None
    retrieved_by: str


@lru_cache(maxsize=1)
def known_codes() -> dict[str, set[str]]:
    with psycopg.connect(get_settings().database_dsn) as conn:
        rows = conn.execute("SELECT rail, code FROM response_codes").fetchall()
    known: dict[str, set[str]] = {}
    for rail, code in rows:
        known.setdefault(rail, set()).add(code.upper())
    return known


def extract_rail(question: str) -> str | None:
    """Longest alias wins, so 'credit card' beats 'card'."""
    lowered = question.lower()
    matches = [
        (len(alias), rail)
        for rail, aliases in RAIL_ALIASES.items()
        for alias in aliases
        if re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", lowered)
    ]
    if not matches:
        return None
    return max(matches)[1]


def extract_codes(question: str, rail: str | None) -> list[tuple[str, str]]:
    """Return (rail, code) pairs the question plausibly names.

    Without a rail, a bare code such as 91 matches on every rail carrying
    it. That is correct: the ambiguity is real and the caller decides how
    to present it.
    """
    codes = known_codes()
    rails = [rail] if rail else list(codes)

    tokens = {
        token.upper()
        for token in CODE_CANDIDATE_RE.findall(question)
        if any(ch.isdigit() for ch in token) or len(token) >= 2
    }

    found: list[tuple[str, str]] = []
    for candidate_rail in rails:
        for token in sorted(tokens):
            if token in codes.get(candidate_rail, set()):
                found.append((candidate_rail, token))
    return found


CARD_SQL = """
SELECT c.chunk_id, c.content, c.rail, c.response_code, c.is_code_card,
       d.provenance, d.title, d.source_name, d.source_url
FROM doc_chunks c JOIN documents d USING (document_id)
WHERE c.rail = %s AND c.response_code = %s
ORDER BY c.is_code_card DESC, LENGTH(c.content)
LIMIT 2
"""

DENSE_SQL = """
SELECT c.chunk_id, c.content, c.rail, c.response_code, c.is_code_card,
       d.provenance, d.title, d.source_name, d.source_url,
       c.embedding <=> %s::vector AS distance
FROM doc_chunks c JOIN documents d USING (document_id)
WHERE (%s::text IS NULL OR c.rail = %s)
ORDER BY c.embedding <=> %s::vector
LIMIT %s
"""


def retrieve(question: str, top_k: int = DEFAULT_TOP_K) -> list[RetrievedChunk]:
    rail = extract_rail(question)
    code_pairs = extract_codes(question, rail)
    vector, _ = embed_texts([question])

    chunks: list[RetrievedChunk] = []
    seen: set[int] = set()

    with psycopg.connect(get_settings().database_dsn) as conn:
        register_vector(conn)

        # Exact metadata lookup first. When a question names a code, the
        # right chunk is known, not searched for.
        for pair_rail, code in code_pairs:
            for row in conn.execute(CARD_SQL, (pair_rail, code)).fetchall():
                if row[0] in seen:
                    continue
                seen.add(row[0])
                chunks.append(
                    RetrievedChunk(*row, distance=None, retrieved_by="code_lookup")
                )

        remaining = max(top_k - len(chunks), 2)
        rows = conn.execute(
            DENSE_SQL, (vector[0], rail, rail, vector[0], remaining + len(seen))
        ).fetchall()

        for row in rows:
            if row[0] in seen or len(chunks) >= top_k:
                continue
            seen.add(row[0])
            chunks.append(
                RetrievedChunk(*row[:9], distance=float(row[9]), retrieved_by="dense")
            )

    return chunks


def format_context(chunks: list[RetrievedChunk]) -> str:
    """Render chunks for the prompt, numbered so the model can cite them."""
    blocks = []
    for index, chunk in enumerate(chunks, start=1):
        header = f"[{index}] {chunk.title} ({chunk.source_name}, {chunk.provenance})"
        blocks.append(f"{header}\n{chunk.content}")
    return "\n\n".join(blocks)
