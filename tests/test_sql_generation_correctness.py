"""Does the generated SQL produce the right answer?

Assertions are on results, never on SQL text. Temperature 0 gives greedy
sampling, not determinism: the same question produces different but
equally correct queries across runs. A test asserting on query structure
would be flaky for reasons that have nothing to do with correctness.

Marked llm: these call the API. Run with: pytest -m llm
"""

import json
from pathlib import Path

import pytest

from hybrid_agent.sql_path.execute import execute_sql, run_question

pytestmark = pytest.mark.llm

GROUND_TRUTH = json.loads(Path("eval/planted_anomalies.json").read_text())
PRIMARY = GROUND_TRUTH["incidents"][0]


def strip_comments(sql: str) -> str:
    return "\n".join(
        line for line in sql.splitlines() if not line.strip().startswith("--")
    )


def test_failure_rate_matches_the_hand_written_baseline():
    """Same question, two authors: the numbers must agree."""
    baseline = execute_sql(
        strip_comments(
            Path("sql/queries/01_failure_rate_by_rail_last_month.sql").read_text()
        )
    )
    assert baseline.ok

    generated = run_question("What was the failure rate for each rail last month?")
    assert generated["answerable"]
    assert generated["result"].ok

    expected = {row[0]: row[3] for row in baseline.rows}
    actual = {
        row[0]: row[len(generated["result"].columns) - 1]
        for row in generated["result"].rows
    }
    assert set(actual) == set(expected), "rails covered differ from the baseline"
    for rail, rate in expected.items():
        assert abs(float(actual[rail]) - float(rate)) < 0.05, rail


def test_spike_question_finds_the_planted_incident():
    outcome = run_question("Which failure code spiked the most last month?")
    assert outcome["answerable"]
    result = outcome["result"]
    assert result.ok and result.rows

    top = result.rows[0]
    assert top[0] == PRIMARY["rail"]
    assert top[1] == PRIMARY["response_code"]

    expected_increase = (
        PRIMARY["count_in_incident_month"] - PRIMARY["count_in_prior_month"]
    )
    assert expected_increase in [v for v in top if isinstance(v, int)]


def test_explanatory_question_is_refused_so_the_router_can_reroute():
    """Session 6 depends on this signal to reach the RAG path."""
    outcome = run_question("What does response code 91 mean?")
    assert not outcome["answerable"]


def test_question_needing_absent_data_is_refused():
    outcome = run_question("Which bank had the most failures?")
    assert not outcome["answerable"]


def test_ambiguous_code_is_resolved_rather_than_refused():
    outcome = run_question("How many transactions failed with code 91?")
    assert outcome["answerable"]
    assert outcome["resolved_ambiguity"]

    rails = {row[0] for row in outcome["result"].rows}
    assert rails == {"CARD", "IMPS"}, "code 91 exists on both rails"


def test_generated_sql_never_uses_wall_clock_time():
    """The data ends 2026-07-31; now() would return nothing."""
    outcome = run_question("What was the failure rate for UPI last month?")
    assert outcome["answerable"]
    lowered = outcome["sql"].lower()
    assert "now()" not in lowered
    assert "current_date" not in lowered
    assert "asia/kolkata" in lowered
