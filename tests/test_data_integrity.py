"""Assert the loaded data matches the committed ground truth.

The golden answers in eval/ are only meaningful if the database actually
contains the data those answers describe. These tests enforce that link.
"""

import json
from pathlib import Path

import pytest
from sqlalchemy import text

from hybrid_agent.db import get_engine

GROUND_TRUTH_PATH = Path("eval/planted_anomalies.json")

# Months must be grouped in IST. occurred_at is TIMESTAMPTZ, stored in UTC,
# so the naive grouping would misfile every transaction between midnight
# and 05:30 IST into the previous month.
IST_MONTH = "to_char(occurred_at AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM')"


@pytest.fixture(scope="module")
def ground_truth() -> dict:
    return json.loads(GROUND_TRUTH_PATH.read_text())


@pytest.fixture(scope="module")
def engine():
    return get_engine()


def test_row_count_matches(engine, ground_truth):
    with engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM transactions")).scalar_one()
    assert count == ground_truth["row_count"]


def test_status_counts_match(engine, ground_truth):
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT status, COUNT(*) FROM transactions GROUP BY status")
        ).all()
    assert {status: count for status, count in rows} == ground_truth["status_counts"]


def test_rail_counts_match(engine, ground_truth):
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT rail, COUNT(*) FROM transactions GROUP BY rail")
        ).all()
    assert {rail: count for rail, count in rows} == ground_truth["rail_counts"]


def test_every_response_code_resolves(engine):
    """The FK guarantees this, so a failure means the constraint is gone."""
    with engine.connect() as conn:
        orphans = conn.execute(
            text(
                "SELECT COUNT(*) FROM transactions t "
                "LEFT JOIN response_codes r "
                "  ON t.rail = r.rail AND t.response_code = r.code "
                "WHERE r.code IS NULL"
            )
        ).scalar_one()
    assert orphans == 0


def test_generated_amount_column_is_correct(engine):
    with engine.connect() as conn:
        mismatches = conn.execute(
            text(
                "SELECT COUNT(*) FROM transactions "
                "WHERE amount <> ROUND(amount_minor::NUMERIC / 100, 2)"
            )
        ).scalar_one()
    assert mismatches == 0


def test_planted_incident_counts_match(engine, ground_truth):
    """The headline assertion: the anomalies really are in the table."""
    with engine.connect() as conn:
        for incident in ground_truth["incidents"]:
            for month_key, expected_key in (
                ("incident_month", "count_in_incident_month"),
                ("prior_month", "count_in_prior_month"),
            ):
                actual = conn.execute(
                    text(
                        f"SELECT COUNT(*) FROM transactions "
                        f"WHERE {IST_MONTH} = :month "
                        f"  AND rail = :rail "
                        f"  AND response_code = :code "
                        f"  AND status = 'FAILED'"
                    ),
                    {
                        "month": incident[month_key],
                        "rail": incident["rail"],
                        "code": incident["response_code"],
                    },
                ).scalar_one()

                assert actual == incident[expected_key], (
                    f"{incident['name']} {month_key}: "
                    f"database has {actual}, ground truth says "
                    f"{incident[expected_key]}"
                )


def test_planted_incident_is_top_ranked_on_its_rail(engine, ground_truth):
    """An agent asked for the top failure code must be able to find it."""
    with engine.connect() as conn:
        for incident in ground_truth["incidents"]:
            expected_rank = incident["rank_among_failure_codes_in_month"]
            if expected_rank is None:
                continue

            ranked = conn.execute(
                text(
                    f"SELECT response_code FROM transactions "
                    f"WHERE {IST_MONTH} = :month "
                    f"  AND rail = :rail AND status = 'FAILED' "
                    f"GROUP BY response_code "
                    f"ORDER BY COUNT(*) DESC, response_code"
                ),
                {"month": incident["incident_month"], "rail": incident["rail"]},
            ).scalars().all()

            actual_rank = ranked.index(incident["response_code"]) + 1
            assert actual_rank == expected_rank
