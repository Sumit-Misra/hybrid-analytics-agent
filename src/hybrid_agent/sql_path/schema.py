"""Schema grounding, generated from the live database.

Introspection rather than a hand-maintained DDL string: a pasted schema
drifts the moment a migration lands, and the model then writes SQL against
a database that no longer exists. Column comments are read from the
catalog, which is why the schema carries COMMENT ON statements.
"""

from __future__ import annotations

from functools import lru_cache

from sqlalchemy import text

from hybrid_agent.db import get_readonly_engine

# Tables the SQL path is allowed to see. doc_chunks is excluded: it holds
# embeddings and belongs to the RAG path.
EXPOSED_TABLES = ("transactions", "response_codes")

# Columns whose distinct values are small enough to enumerate, so the model
# filters on real values instead of plausible-looking guesses.
ENUMERATED_COLUMNS = {
    "transactions": ("rail", "status", "merchant_category"),
    "response_codes": ("rail", "category"),
}

COLUMNS_SQL = """
SELECT c.table_name,
       c.column_name,
       c.data_type,
       c.is_nullable,
       col_description(pc.oid, c.ordinal_position) AS comment
FROM information_schema.columns c
JOIN pg_class pc ON pc.relname = c.table_name
JOIN pg_namespace pn ON pn.oid = pc.relnamespace AND pn.nspname = 'public'
WHERE c.table_schema = 'public' AND c.table_name = ANY(:tables)
ORDER BY c.table_name, c.ordinal_position
"""

TABLE_COMMENT_SQL = """
SELECT relname, obj_description(oid) FROM pg_class
WHERE relname = ANY(:tables) AND relkind = 'r'
"""


def _date_range(conn) -> tuple[str, str]:
    row = conn.execute(
        text(
            "SELECT MIN(occurred_at AT TIME ZONE 'Asia/Kolkata')::date, "
            "       MAX(occurred_at AT TIME ZONE 'Asia/Kolkata')::date "
            "FROM transactions"
        )
    ).one()
    return str(row[0]), str(row[1])


@lru_cache(maxsize=1)
def build_schema_context() -> str:
    """Render the grounding block injected into the SQL prompt."""
    engine = get_readonly_engine()
    parts: list[str] = []

    with engine.connect() as conn:
        table_comments = dict(
            conn.execute(
                text(TABLE_COMMENT_SQL), {"tables": list(EXPOSED_TABLES)}
            ).all()
        )
        columns = conn.execute(
            text(COLUMNS_SQL), {"tables": list(EXPOSED_TABLES)}
        ).all()

        by_table: dict[str, list] = {}
        for row in columns:
            by_table.setdefault(row.table_name, []).append(row)

        for table in EXPOSED_TABLES:
            parts.append(f"TABLE {table}")
            if table_comments.get(table):
                parts.append(f"  -- {table_comments[table]}")

            for row in by_table.get(table, []):
                nullable = "" if row.is_nullable == "NO" else " NULL"
                line = f"  {row.column_name} {row.data_type}{nullable}"
                if row.comment:
                    line += f"\n      -- {row.comment}"
                parts.append(line)

            for column in ENUMERATED_COLUMNS.get(table, ()):
                values = conn.execute(
                    text(
                        f"SELECT DISTINCT {column} FROM {table} "
                        f"ORDER BY {column}"
                    )
                ).scalars().all()
                if len(values) <= 30:
                    rendered = ", ".join(f"'{v}'" for v in values)
                    parts.append(f"  values of {column}: {rendered}")

            parts.append("")

        earliest, latest = _date_range(conn)

    parts.append("RELATIONSHIPS")
    parts.append(
        "  transactions.(rail, response_code) references "
        "response_codes.(rail, code) -- composite, join on BOTH columns"
    )
    parts.append("")
    parts.append("CRITICAL RULES")
    parts.append(
        f"  1. The data covers {earliest} to {latest} in IST. There is no "
        "data after that date. Never use now() or CURRENT_DATE for relative "
        "time; derive windows from MAX(occurred_at) in the table instead."
    )
    parts.append(
        "  2. occurred_at is TIMESTAMPTZ stored in UTC. Every date or month "
        "grouping must use occurred_at AT TIME ZONE 'Asia/Kolkata'. Grouping "
        "without it misfiles every transaction before 05:30 IST into the "
        "previous day or month."
    )
    parts.append(
        "  3. Use the amount column (rupees) for sums and averages. "
        "amount_minor is paise."
    )
    parts.append(
        "  4. Response codes are namespaced per rail. Card 91 and IMPS 91 "
        "are unrelated. Always join on both rail and code."
    )
    parts.append(
        "  5. Failure rate means the share of rows where status = 'FAILED'."
    )

    return "\n".join(parts)
