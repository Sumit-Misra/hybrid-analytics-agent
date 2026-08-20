"""Bulk-load generated transactions into Postgres using COPY.

TRUNCATE and COPY run in one transaction, so a constraint violation
leaves the previous contents intact rather than an empty table.

Order matters. The composite foreign key means every (rail, response_code)
pair must already exist in response_codes, so the correct sequence is:

    1. ./scripts/apply_sql.sh sql/002_seed_response_codes.sql
    2. python scripts/generate_transactions.py
    3. python scripts/load_transactions.py

Loading before seeding a newly introduced code aborts the whole load.
"""

import sys
from pathlib import Path

import psycopg

from hybrid_agent.config import get_settings

CSV_PATH = Path("data/generated/transactions.csv")

# Explicit column list. The amount column is GENERATED ALWAYS and must
# not appear here; Postgres computes it from amount_minor.
COLUMNS = (
    "transaction_id",
    "occurred_at",
    "rail",
    "amount_minor",
    "currency",
    "status",
    "response_code",
    "merchant_category",
)

CHUNK_BYTES = 1 << 20


def main() -> None:
    if not CSV_PATH.exists():
        sys.exit(
            f"{CSV_PATH} not found. Run scripts/generate_transactions.py first."
        )

    settings = get_settings()
    copy_sql = (
        f"COPY transactions ({', '.join(COLUMNS)}) "
        "FROM STDIN WITH (FORMAT csv, HEADER true)"
    )

    with psycopg.connect(settings.database_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE transactions")

            with CSV_PATH.open("rb") as handle, cur.copy(copy_sql) as copy:
                while chunk := handle.read(CHUNK_BYTES):
                    copy.write(chunk)

            # Refresh planner statistics. Without this the planner still
            # believes the table is empty and ignores the indexes.
            cur.execute("ANALYZE transactions")

            loaded = cur.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]

        conn.commit()

    print(f"loaded {loaded:,} rows into transactions")


if __name__ == "__main__":
    main()
