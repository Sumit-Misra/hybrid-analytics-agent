"""RAG path behaviour.

Split by cost: rail and code extraction are pure functions and run in the
default suite; retrieval and generation hit the database and the API and
are marked llm.
"""

import pytest

from hybrid_agent.rag_path.retrieve import extract_codes, extract_rail


class TestRailExtraction:
    @pytest.mark.parametrize(
        "question,expected",
        [
            ("What does UPI code U30 mean?", "UPI"),
            ("Why did my credit card get declined?", "CARD"),
            ("IMPS transfer failed", "IMPS"),
            ("NEFT batch cutoff", "NEFT"),
            ("RTGS settlement window", "RTGS"),
            ("What is the capital of France?", None),
            ("Which failure code spiked last month?", None),
        ],
    )
    def test_extracts_rail(self, question, expected):
        assert extract_rail(question) == expected

    def test_longest_alias_wins(self):
        """'credit card' and 'card' both match; the longer one decides."""
        assert extract_rail("credit card declined") == "CARD"

    def test_does_not_match_inside_words(self):
        assert extract_rail("the upiary was strange") is None


class TestCodeExtraction:
    def test_finds_code_when_rail_is_known(self):
        assert ("UPI", "U30") in extract_codes("what is U30", "UPI")

    def test_bare_code_matches_every_rail_carrying_it(self):
        """Code 91 exists on CARD and IMPS and means different things."""
        found = dict(extract_codes("what does code 91 mean", None))
        assert found.get("CARD") == "91"
        assert found.get("IMPS") == "91"

    def test_unknown_code_is_not_matched(self):
        assert extract_codes("what does ZZ99 mean", "UPI") == []


@pytest.mark.llm
class TestGroundedAnswers:
    def test_off_topic_question_is_refused(self):
        from hybrid_agent.rag_path.answer import answer_question

        assert not answer_question("What is the capital of France?").grounded

    def test_nonexistent_code_is_refused_despite_plausible_context(self):
        """Retrieval returns real UPI codes; the model must still refuse."""
        from hybrid_agent.rag_path.answer import answer_question

        assert not answer_question("What does UPI code ZZ99 mean?").grounded

    def test_known_code_is_answered_with_valid_citations(self):
        from hybrid_agent.rag_path.answer import answer_question

        result = answer_question("What does UPI response code U30 mean?")
        assert result.grounded
        assert result.cited_sources
        assert not result.invalid_citations

    def test_synthetic_sources_are_always_disclosed(self):
        """Enforced in code, not left to the model.

        Asserts that a disclosure is present, not that it uses particular
        wording: the caveat is user-facing prose and may be rephrased.
        """
        from hybrid_agent.rag_path.answer import (
            SYNTHETIC_DISCLOSURE,
            answer_question,
        )

        result = answer_question("What should I do when IMPS returns 91?")
        assert result.grounded
        assert result.used_synthetic
        assert SYNTHETIC_DISCLOSURE in result.caveat

    def test_public_only_answers_carry_no_synthetic_disclosure(self):
        """The disclosure must not be attached indiscriminately."""
        from hybrid_agent.rag_path.answer import (
            SYNTHETIC_DISCLOSURE,
            answer_question,
        )

        result = answer_question("What does UPI response code U30 mean?")
        assert result.grounded
        assert not result.used_synthetic
        assert SYNTHETIC_DISCLOSURE not in result.caveat

    def test_ambiguous_code_covers_both_rails(self):
        from hybrid_agent.rag_path.answer import answer_question

        result = answer_question("What does response code 91 mean?")
        assert result.grounded
        rails = {result.chunks[n - 1].rail for n in result.cited_sources}
        assert {"CARD", "IMPS"} <= rails
