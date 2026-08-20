"""Compare dense, lexical, and fused retrieval on code-lookup queries.

Dense embeddings are known to be weak on short alphanumeric identifiers:
the string U30 carries almost no distributional meaning, so cosine
similarity ranks it against paraphrases of its surrounding prose rather
than against the token itself. This script measures whether that is
happening here rather than assuming it.
"""

import psycopg
from pgvector.psycopg import register_vector

from hybrid_agent.config import get_settings
from hybrid_agent.ingestion.embed import embed_texts

QUERIES = [
    ("why did the UPI debit fail at the remitter bank?", "UPI", "U30"),
    ("what does UPI response code U30 mean?", "UPI", "U30"),
    ("what does response code 91 mean for cards?", "CARD", "91"),
    ("what should I do when IMPS returns 91?", "IMPS", "91"),
]

DENSE_SQL = """
SELECT chunk_id, rail, response_code, is_code_card,
       embedding <=> %s::vector AS distance
FROM doc_chunks
ORDER BY embedding <=> %s::vector
LIMIT 30
"""

# to_tsquery with OR, not plainto_tsquery. plainto_tsquery ANDs every
# term, so a natural-language question demands that a chunk contain all of
# its words -- which a terse code card never does. OR ranks by how many
# query terms a chunk matches instead of requiring all of them.
LEXICAL_SQL = """
SELECT chunk_id, rail, response_code, is_code_card,
       ts_rank(content_tsv, to_tsquery('english', %s)) AS rank
FROM doc_chunks
WHERE content_tsv @@ to_tsquery('english', %s)
ORDER BY rank DESC
LIMIT 30
"""

STOPWORDS = {"what", "does", "mean", "when", "should", "the", "for", "and",
             "did", "why", "how", "returns", "return", "with", "that"}


def to_or_query(question: str) -> str:
    """Turn a question into an OR tsquery of its meaningful terms."""
    terms = [
        "".join(ch for ch in word if ch.isalnum())
        for word in question.lower().split()
    ]
    terms = [t for t in terms if len(t) > 2 and t not in STOPWORDS]
    return " | ".join(dict.fromkeys(terms))


# Same dense search, restricted to chunks belonging to one rail.
# 216 of 304 chunks are UPI table windows, and they are semantically close
# to almost any payments question, so they crowd top-k regardless of what
# was asked. Filtering on a metadata field the schema already carries is
# cheaper and more reliable than trying to out-rank them.
FILTERED_SQL = """
SELECT chunk_id, rail, response_code, is_code_card,
       embedding <=> %s::vector AS distance
FROM doc_chunks
WHERE rail = %s
ORDER BY embedding <=> %s::vector
LIMIT 30
"""


def rank_of(rows, rail, code) -> str:
    """Rank of the first chunk tagged with this code.

    Deliberately not restricted to code cards: runbook sections are the
    correct answer for IMPS, NEFT and RTGS, and they are never cards.
    """
    for position, row in enumerate(rows, start=1):
        if row[1] == rail and row[2] == code:
            return f"{position}{'*' if row[3] else ''}"
    return "miss"


def reciprocal_rank_fusion(dense, lexical, k: int = 60) -> list:
    """Combine two rankings by summing 1/(k + rank) for each list.

    RRF needs no score normalisation, which matters because cosine
    distance and ts_rank are not on comparable scales.
    """
    scores: dict[int, float] = {}
    meta: dict[int, tuple] = {}
    for rows in (dense, lexical):
        for position, row in enumerate(rows, start=1):
            scores[row[0]] = scores.get(row[0], 0.0) + 1.0 / (k + position)
            meta[row[0]] = row
    ordered = sorted(scores, key=lambda cid: scores[cid], reverse=True)
    return [meta[cid] for cid in ordered]


def main() -> None:
    with psycopg.connect(get_settings().database_dsn) as conn:
        register_vector(conn)

        counts = conn.execute(
            "SELECT COALESCE(rail, 'untagged'), COUNT(*) FROM doc_chunks "
            "GROUP BY 1 ORDER BY 2 DESC"
        ).fetchall()
        total = sum(count for _, count in counts)
        print("corpus balance:")
        for label, count in counts:
            print(f"  {label:10} {count:4}  {100 * count / total:5.1f}%")
        print()

        print(f"{'query':44} {'dense':>10} {'lexical':>10} "
              f"{'fused':>10} {'rail-filtered':>14}")
        print("-" * 92)

        for query, rail, code in QUERIES:
            vector, _ = embed_texts([query])
            dense = conn.execute(DENSE_SQL, (vector[0], vector[0])).fetchall()
            or_query = to_or_query(query)
            lexical = conn.execute(LEXICAL_SQL, (or_query, or_query)).fetchall()
            fused = reciprocal_rank_fusion(dense, lexical)
            filtered = conn.execute(
                FILTERED_SQL, (vector[0], rail, vector[0])
            ).fetchall()

            print(
                f"{query[:42]:44} "
                f"{rank_of(dense, rail, code):>10} "
                f"{rank_of(lexical, rail, code):>10} "
                f"{rank_of(fused, rail, code):>10} "
                f"{rank_of(filtered, rail, code):>14}"
            )

        print("\nrank of the correct chunk, 1 is best, * means a code card")


if __name__ == "__main__":
    main()
