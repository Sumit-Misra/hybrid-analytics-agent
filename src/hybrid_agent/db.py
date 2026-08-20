"""Database engines.

Two engines exist on purpose. The read-only engine connects as a Postgres
role with SELECT and nothing else, and with default_transaction_read_only
set at the role level. Model-generated SQL runs only on that engine, so a
generated write fails in the database rather than relying on a validator.
"""

from functools import lru_cache

from sqlalchemy import Engine, create_engine, text

from hybrid_agent.config import get_settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Full-privilege engine: migrations, data loading, embedding writes."""
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        future=True,
    )


@lru_cache(maxsize=1)
def get_readonly_engine() -> Engine:
    """Least-privilege engine. The text-to-SQL path uses this and only this."""
    settings = get_settings()
    return create_engine(
        settings.readonly_database_url,
        pool_pre_ping=True,
        future=True,
    )


def healthcheck() -> dict[str, str]:
    """Confirm both engines connect and report what the server sees."""
    result: dict[str, str] = {}

    with get_engine().connect() as conn:
        result["app_user"] = conn.execute(text("SELECT current_user")).scalar_one()
        result["server_version"] = conn.execute(
            text("SHOW server_version")
        ).scalar_one()
        result["vector_extension"] = conn.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one()

    with get_readonly_engine().connect() as conn:
        result["readonly_user"] = conn.execute(text("SELECT current_user")).scalar_one()
        result["readonly_transaction_mode"] = conn.execute(
            text("SHOW default_transaction_read_only")
        ).scalar_one()
        result["readonly_statement_timeout"] = conn.execute(
            text("SHOW statement_timeout")
        ).scalar_one()

    return result
