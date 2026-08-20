"""The hand-written baseline queries are the correctness target for the
text-to-SQL path, so they must stay runnable and keep agreeing with the
committed ground truth."""

import json
from pathlib import Path

import pytest
from sqlalchemy import text

from hybrid_agent.db import get_readonly_engine

QUERY_DIR = Path("sql/queries")
QUERY_FILES = sorted(QUERY_DIR.glob("*.sql"))


@pytest.fixture(scope="module")
def engine():
    return get_readonly_engine()


@pytest.fixture(scope="module")
def ground_truth() -> dict:
    return json.loads(Path("eval/planted_anomalies.json").read_text())


def test_query_directory_is_not_empty():
    assert QUERY_FILES


@pytest.mark.parametrize("path", QUERY_FILES, ids=lambda p: p.name)
def test_query_runs_readonly_and_returns_rows(engine, path):
    with engine.connect() as conn:
        rows = conn.execute(text(path.read_text())).fetchall()
    assert rows, f"{path.name} returned no rows"


@pytest.mark.parametrize("path", QUERY_FILES, ids=lambda p: p.name)
def test_query_documents_its_question(path):
    """Each file pairs a plain-English question with verified SQL."""
    assert any(
        line.startswith("-- Question:") for line in path.read_text().splitlines()
    ), f"{path.name} has no '-- Question:' header"


def test_top_failure_code_last_month_matches_ground_truth(engine, ground_truth):
    sql = (QUERY_DIR / "02_top_failure_codes_last_month.sql").read_text()
    with engine.connect() as conn:
        top = conn.execute(text(sql)).fetchone()

    primary = ground_truth["incidents"][0]
    assert top.rail == primary["rail"]
    assert top.response_code == primary["response_code"]
    assert top.failure_count == primary["count_in_incident_month"]


def test_biggest_month_over_month_increase_is_the_planted_incident(
    engine, ground_truth
):
    sql = (QUERY_DIR / "06_code_spike_month_over_month.sql").read_text()
    with engine.connect() as conn:
        top = conn.execute(text(sql)).fetchone()

    primary = ground_truth["incidents"][0]
    expected = (
        primary["count_in_incident_month"] - primary["count_in_prior_month"]
    )
    assert top.rail == primary["rail"]
    assert top.response_code == primary["response_code"]
    assert top.absolute_increase == expected
