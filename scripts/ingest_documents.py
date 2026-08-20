"""Chunk, embed, and store the document corpus.

This is the only script in the project that costs money. Run
scripts/plan_chunks.py first to preview what it will do.
"""

import argparse

import psycopg

from hybrid_agent.config import get_settings
from hybrid_agent.ingestion.chunk import build_plan
from hybrid_agent.ingestion.load import ingest, load_known_codes

USD_PER_MILLION_TOKENS = 0.02


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-embed even when a document's content hash is unchanged",
    )
    args = parser.parse_args()

    with psycopg.connect(get_settings().database_dsn) as conn:
        known = load_known_codes(conn)

    stats = ingest(build_plan(known), force=args.force)

    cost = stats["tokens"] / 1_000_000 * USD_PER_MILLION_TOKENS
    print(
        f"\ndocuments ingested : {stats['ingested']}"
        f"\ndocuments skipped  : {stats['skipped']}"
        f"\nchunks written     : {stats['chunks']:,}"
        f"\ntokens billed      : {stats['tokens']:,}"
        f"\nactual cost        : USD {cost:.4f}"
    )


if __name__ == "__main__":
    main()
