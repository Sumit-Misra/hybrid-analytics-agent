"""The router, end to end.

Marked llm: every test drives the full graph. Assertions are on the route
taken and the trail structure, never on wording, because generation is
non-deterministic even at temperature 0.
"""

import pytest

from hybrid_agent.graph.build import ask
from hybrid_agent.graph.state import Route

pytestmark = pytest.mark.llm


def nodes(state) -> list[str]:
    return [step.node for step in state.get("trail", [])]


class TestRouting:
    def test_quantitative_question_takes_the_sql_path(self):
        state = ask("What was the failure rate for each rail last month?")
        assert state["route"] is Route.SQL
        assert "sql" in nodes(state)
        assert state["sql_row_count"] > 0

    def test_explanatory_question_takes_the_rag_path(self):
        state = ask("What does UPI response code U30 mean?")
        assert state["route"] is Route.RAG
        assert "rag" in nodes(state)
        assert state["rag_citations"]

    def test_off_topic_question_runs_no_path(self):
        state = ask("What is the capital of France?")
        assert state["route"] is Route.UNSUPPORTED
        assert nodes(state) == ["classify", "unsupported"]


class TestHybrid:
    def test_hybrid_runs_both_legs_and_reconciles(self):
        state = ask("Which failure code spiked most last month and what causes it?")
        assert state["route"] is Route.HYBRID
        trail = nodes(state)
        assert "hybrid_sql" in trail
        assert "hybrid_rag" in trail
        assert trail[-1] == "compose"

    def test_hybrid_question_is_decomposed_before_dispatch(self):
        """Each path refuses the other's clause, so it must be split."""
        state = ask("Which failure code spiked most last month and what causes it?")
        assert state["sql_focus"]
        assert state["rag_focus"]
        assert state["sql_focus"] != state["rag_focus"]

    def test_documentation_leg_is_conditioned_on_the_query_result(self):
        """"What causes it?" has no referent until the query has run."""
        state = ask("Which failure code spiked most last month and what causes it?")
        rag_steps = [s for s in state["trail"] if s.node == "hybrid_rag"]
        assert rag_steps
        assert rag_steps[0].data.get("conditioned_on")


class TestRecovery:
    def test_reroute_fires_when_the_chosen_path_declines(self):
        """A demonstrated reroute, found by probing rather than assumed.

        The classifier reads "how many different" as quantitative and
        chooses SQL. The SQL chain reports it cannot answer, because the
        schema has no bank column, and the recovery edge routes to
        documentation.

        Note what this does and does not show: the question is genuinely
        unanswerable by either path, so the reroute demonstrates that the
        router tries the alternative before giving up, not that it
        rescued an answer.
        """
        state = ask("How many different banks appear in the transaction data?")
        assert state["recovery_count"] == 1
        assert "recover" in nodes(state)
        assert state["sql_answerable"] is False

    def test_recovery_never_exceeds_the_cap(self):
        from hybrid_agent.graph.state import MAX_RECOVERIES

        for question in (
            "How many different banks appear in the transaction data?",
            "What is our marketing budget this quarter?",
        ):
            assert ask(question)["recovery_count"] <= MAX_RECOVERIES


class TestTermination:
    @pytest.mark.parametrize(
        "question",
        [
            "What was the failure rate last month?",
            "What does response code 91 mean?",
            "Which code spiked most and why?",
            "What is the capital of France?",
            "How many different banks appear in the transaction data?",
        ],
    )
    def test_every_question_terminates_with_an_answer(self, question):
        state = ask(question)
        assert state.get("answer")
        assert nodes(state)[-1] in ("compose", "unsupported")
