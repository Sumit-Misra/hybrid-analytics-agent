"""Execute the hand-written baseline queries and print their results.

Runs as haa_readonly on purpose: if a baseline query cannot run under the
least-privilege role, the agent's generated equivalent cannot either.
"""

from pathlib import Path

from sqlalchemy import text

from hybrid_agent.db import get_readonly_engine

QUERY_DIR = Path("sql/queries")


def main() -> None:
    engine = get_readonly_engine()

    for path in sorted(QUERY_DIR.glob("*.sql")):
        sql = path.read_text()
        question = next(
            (
                line.removeprefix("-- Question:").strip()
                for line in sql.splitlines()
                if line.startswith("-- Question:")
            ),
            path.stem,
        )

        print(f"\n{'=' * 78}\n{path.name}\n{question}\n{'-' * 78}")

        with engine.connect() as conn:
            result = conn.execute(text(sql))
            columns = list(result.keys())
            rows = result.fetchall()

        print(" | ".join(columns))
        for row in rows[:12]:
            print(" | ".join("" if v is None else str(v) for v in row))
        if len(rows) > 12:
            print(f"... {len(rows) - 12} more rows")


if __name__ == "__main__":
    main()
