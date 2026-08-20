"""Write documents and embedded chunks into Postgres.

Idempotent by content hash: a document whose extracted text is unchanged
is skipped without re-embedding. A changed document is replaced whole,
relying on ON DELETE CASCADE to clear its old chunks, because partial
updates across a re-chunked document are not reliably expressible.
"""

from __future__ import annotations

import hashlib
import uuid

import psycopg
from pgvector.psycopg import register_vector

from hybrid_agent.config import get_settings
from hybrid_agent.ingestion.chunk import DocumentPlan
from hybrid_agent.ingestion.embed import count_tokens, embed_texts

# Fixed namespace so document ids are stable across re-ingestion.
DOCUMENT_NAMESPACE = uuid.UUID("6f3a1c92-6d5b-4a1e-9a7f-2b8c4d5e6f70")


def document_id_for(filename: str) -> uuid.UUID:
    return uuid.uuid5(DOCUMENT_NAMESPACE, filename)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_known_codes(conn: psycopg.Connection) -> dict[str, set[str]]:
    known: dict[str, set[str]] = {}
    for rail, code in conn.execute("SELECT rail, code FROM response_codes"):
        known.setdefault(rail, set()).add(code.upper())
    return known


def ingest(plans: list[DocumentPlan], force: bool = False) -> dict:
    settings = get_settings()
    stats = {"ingested": 0, "skipped": 0, "chunks": 0, "tokens": 0}

    with psycopg.connect(settings.database_dsn) as conn:
        register_vector(conn)

        for plan in plans:
            filename = plan.entry["filename"]
            doc_id = document_id_for(filename)
            digest = content_hash(plan.text)

            existing = conn.execute(
                "SELECT content_sha256 FROM documents WHERE document_id = %s",
                (doc_id,),
            ).fetchone()

            if existing and existing[0] == digest and not force:
                print(f"skip     {filename} (unchanged)")
                stats["skipped"] += 1
                continue

            if existing:
                # CASCADE clears the old chunks.
                conn.execute("DELETE FROM documents WHERE document_id = %s", (doc_id,))

            print(f"ingest   {filename} ({len(plan.chunks)} chunks)")
            vectors, tokens = embed_texts([c.content for c in plan.chunks])

            conn.execute(
                """
                INSERT INTO documents (
                    document_id, title, source_name, source_url,
                    doc_type, content_sha256, provenance
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    doc_id,
                    plan.entry["title"],
                    plan.entry["source_name"],
                    plan.entry.get("source_url"),
                    plan.entry["doc_type"],
                    digest,
                    plan.entry.get("provenance", "PUBLIC"),
                ),
            )

            rows = [
                (
                    doc_id,
                    chunk.chunk_index,
                    chunk.content,
                    count_tokens(chunk.content),
                    chunk.rail,
                    chunk.response_code,
                    vector,
                    chunk.is_code_card,
                )
                for chunk, vector in zip(plan.chunks, vectors, strict=True)
            ]

            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO doc_chunks (
                        document_id, chunk_index, content, token_count,
                        rail, response_code, embedding, is_code_card
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    rows,
                )

            stats["ingested"] += 1
            stats["chunks"] += len(rows)
            stats["tokens"] += tokens

        conn.commit()

    return stats
