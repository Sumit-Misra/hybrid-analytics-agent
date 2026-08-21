"""Which codes the documentation leg is conditioned on.

The generated query's LIMIT is non-deterministic: the same question has
produced both LIMIT 1 and LIMIT 10. Keying the number of subjects off the
row count therefore made retrieval quality vary between runs. It is keyed
off the question instead.
"""

from hybrid_agent.graph.paths import _codes_from_sql_result

COLUMNS = ["rail", "response_code", "last_month_count", "increase"]
ROWS = [
    ("UPI", "U30", 399, 288),
    ("CARD", "51", 138, 24),
    ("CARD", "57", 39, 21),
]


def state(question: str, rows=ROWS) -> dict:
    return {"question": question, "sql_columns": COLUMNS, "sql_rows": rows}


class TestSuperlativeQuestions:
    def test_takes_only_the_top_code(self):
        """"Which spiked most" has one answer, whatever the LIMIT was."""
        codes = _codes_from_sql_result(state("Which code spiked most last month?"))
        assert codes == ["UPI response code U30"]

    def test_row_count_does_not_change_the_subject(self):
        one_row = _codes_from_sql_result(state("Which failed most?", ROWS[:1]))
        ten_rows = _codes_from_sql_result(state("Which failed most?", ROWS))
        assert one_row == ten_rows

    def test_recognises_several_superlative_forms(self):
        for question in (
            "Which code is the worst?",
            "What is the highest failure code?",
            "Show me the top failure code",
        ):
            assert len(_codes_from_sql_result(state(question))) == 1


class TestNonSuperlativeQuestions:
    def test_takes_a_bounded_number_of_codes(self):
        codes = _codes_from_sql_result(state("What codes failed and what do they mean?"))
        assert 1 <= len(codes) <= 2


class TestNoCodes:
    def test_returns_empty_when_the_result_has_no_code_column(self):
        assert _codes_from_sql_result(
            {
                "question": "Which rail failed most?",
                "sql_columns": ["rail", "failure_rate"],
                "sql_rows": [("UPI", 7.35)],
            }
        ) == []

    def test_returns_empty_on_no_rows(self):
        assert _codes_from_sql_result(state("Which failed most?", [])) == []
