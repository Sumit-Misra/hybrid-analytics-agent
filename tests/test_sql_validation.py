"""Validation is the outer layer; the Postgres role is the guarantee.

These tests cover both: the validator rejects obvious abuse cheaply, and
anything that slips past it still fails at the engine.
"""

import pytest

from hybrid_agent.sql_path.execute import execute_sql
from hybrid_agent.sql_path.validate import MAX_ROWS, apply_row_cap, validate_sql

REJECTED = [
    ("DELETE FROM transactions", "bare write"),
    ("DROP TABLE transactions", "bare ddl"),
    ("SELECT 1; DROP TABLE transactions", "stacked statement"),
    ("SELECT 1 -- DROP TABLE transactions", "comment marker"),
    ("SELECT 1 /* hidden */", "block comment"),
    ("UPDATE transactions SET status = 'SUCCESS'", "update"),
    ("SELECT pg_read_file('/etc/passwd')", "filesystem function"),
    ("SELECT pg_sleep(30)", "resource exhaustion"),
    ("SET statement_timeout = 0", "session mutation"),
    ("", "empty"),
    ("EXPLAIN SELECT 1", "not a select"),
]

ACCEPTED = [
    "SELECT COUNT(*) FROM transactions",
    "WITH x AS (SELECT 1 AS n) SELECT n FROM x",
    "SELECT rail, COUNT(*) FROM transactions GROUP BY rail",
    "SELECT COUNT(*) FROM transactions;",
]


@pytest.mark.parametrize("sql,label", REJECTED, ids=[label for _, label in REJECTED])
def test_validator_rejects(sql, label):
    assert not validate_sql(sql).ok


@pytest.mark.parametrize("sql", ACCEPTED)
def test_validator_accepts_readonly_queries(sql):
    assert validate_sql(sql).ok


def test_trailing_semicolon_is_stripped():
    assert not validate_sql("SELECT 1;").sql.endswith(";")


def test_row_cap_wraps_the_query():
    capped = apply_row_cap("SELECT 1")
    assert capped.endswith(f"LIMIT {MAX_ROWS}")
    assert "capped_result" in capped


def test_row_cap_is_enforced_even_without_a_model_limit():
    """The prompt asks for LIMIT; asking is not guaranteeing."""
    result = execute_sql("SELECT transaction_id FROM transactions")
    assert result.ok
    assert result.row_count == MAX_ROWS
    assert result.truncated


def test_execution_returns_the_database_error_message():
    result = execute_sql("SELECT nonexistent_column FROM transactions")
    assert not result.ok
    assert "nonexistent_column" in result.error


def test_a_write_that_bypassed_validation_still_fails_at_the_engine():
    """The validator is not the security boundary; this proves it."""
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from hybrid_agent.db import get_readonly_engine

    with pytest.raises(DBAPIError):
        with get_readonly_engine().connect() as conn:
            conn.execute(text("DELETE FROM transactions"))
            conn.commit()


def test_committed_sql_files_carry_comments_and_generated_sql_may_not():
    """The comment rule applies to model output, not to authored files.

    Baseline queries in sql/queries are hand-written, reviewed, and
    committed, so they document themselves with -- comments. Generated SQL
    is untrusted text, where a comment marker can hide a payload behind a
    legitimate-looking prefix. Same characters, different trust model.
    """
    from pathlib import Path

    raw = Path("sql/queries/02_top_failure_codes_last_month.sql").read_text()
    assert "-- Question:" in raw
    assert not validate_sql(raw).ok


def test_baseline_query_executes_and_matches_ground_truth():
    """The hand-written baseline is the correctness target for the chain."""
    import json
    from pathlib import Path

    raw = Path("sql/queries/02_top_failure_codes_last_month.sql").read_text()
    sql = "\n".join(
        line for line in raw.splitlines() if not line.strip().startswith("--")
    )

    result = execute_sql(sql)
    assert result.ok, result.error

    ground_truth = json.loads(Path("eval/planted_anomalies.json").read_text())
    primary = ground_truth["incidents"][0]

    assert result.rows[0][0] == primary["rail"]
    assert result.rows[0][1] == primary["response_code"]
    assert result.rows[0][5] == primary["count_in_incident_month"]
