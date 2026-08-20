"""Guardrail tests for the read-only connection.

These tests assert that things are IMPOSSIBLE, not that they work. They
exist so that a future change which loosens the grant fails CI loudly.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from hybrid_agent.db import get_engine, get_readonly_engine, healthcheck


def test_both_engines_connect_as_expected_roles():
    info = healthcheck()
    assert info["app_user"] == "haa_app"
    assert info["readonly_user"] == "haa_readonly"


def test_pgvector_extension_is_available():
    info = healthcheck()
    assert info["vector_extension"]


def test_readonly_role_opens_read_only_transactions():
    info = healthcheck()
    assert info["readonly_transaction_mode"] == "on"


def test_readonly_role_has_a_statement_timeout():
    """An unbounded model-generated join must not be able to pin the CPU."""
    info = healthcheck()
    assert info["readonly_statement_timeout"] == "15s"


def test_readonly_role_can_select():
    with get_readonly_engine().connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM transactions")).scalar_one()
    assert count >= 0


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO response_codes (rail, code, short_description, category) "
        "VALUES ('UPI', 'XX', 'injected', 'TECHNICAL')",
        "UPDATE transactions SET status = 'SUCCESS'",
        "DELETE FROM transactions",
        "DROP TABLE transactions",
        "CREATE TABLE evil (id INT)",
        "TRUNCATE transactions",
    ],
)
def test_readonly_role_cannot_mutate(statement):
    """Every one of these is something a model could plausibly emit."""
    with pytest.raises(DBAPIError):
        with get_readonly_engine().connect() as conn:
            conn.execute(text(statement))
            conn.commit()


def test_app_role_can_still_write():
    """Sanity check: the guard constrains the read-only role, not the app."""
    with get_engine().connect() as conn:
        conn.execute(
            text(
                "INSERT INTO response_codes (rail, code, short_description, category) "
                "VALUES ('UPI', 'T0', 'temp test row', 'TECHNICAL')"
            )
        )
        found = conn.execute(
            text("SELECT COUNT(*) FROM response_codes WHERE code = 'T0'")
        ).scalar_one()
        conn.rollback()

    assert found == 1

    with get_engine().connect() as conn:
        remaining = conn.execute(
            text("SELECT COUNT(*) FROM response_codes WHERE code = 'T0'")
        ).scalar_one()
    assert remaining == 0
