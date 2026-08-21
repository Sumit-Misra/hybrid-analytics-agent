"""Path nodes in isolation, before any graph wiring.

Nodes are plain functions from state to a state update, so they are
testable without compiling a graph. Every test asserts on the flag the
recovery edge will read, because that flag is the contract between a node
and the router.
"""

import pytest

pytestmark = pytest.mark.llm


class TestSqlNode:
    def test_quantitative_question_produces_rows(self):
        from hybrid_agent.graph.paths import sql_node

        update = sql_node({"question": "What was the failure rate by rail last month?"})
        assert update["sql_answerable"]
        assert update["sql_row_count"] > 0
        assert not update["sql_error"]

    def test_explanatory_question_sets_the_reroute_flag(self):
        """This flag is how the router learns it picked the wrong path."""
        from hybrid_agent.graph.paths import sql_node

        update = sql_node({"question": "What does response code 91 mean?"})
        assert update["sql_answerable"] is False
        assert update["sql_reasoning"]

    def test_every_outcome_appends_exactly_one_trail_step(self):
        from hybrid_agent.graph.paths import sql_node

        for question in (
            "How many transactions were there in June?",
            "What does response code 91 mean?",
        ):
            update = sql_node({"question": question})
            assert len(update["trail"]) == 1
            assert update["trail"][0].node == "sql"


class TestRagNode:
    def test_documentation_question_is_answered_with_citations(self):
        from hybrid_agent.graph.paths import rag_node

        update = rag_node({"question": "What does UPI response code U30 mean?"})
        assert update["rag_grounded"]
        assert update["rag_citations"]
        assert update["rag_citations"][0]["provenance"] in ("PUBLIC", "SYNTHETIC")

    def test_off_topic_question_sets_the_reroute_flag(self):
        from hybrid_agent.graph.paths import rag_node

        update = rag_node({"question": "What is the capital of France?"})
        assert update["rag_grounded"] is False

    def test_citations_carry_provenance_for_the_final_answer(self):
        from hybrid_agent.graph.paths import rag_node

        update = rag_node({"question": "What should I do when IMPS returns 91?"})
        assert update["rag_used_synthetic"]
        assert any(c["provenance"] == "SYNTHETIC" for c in update["rag_citations"])


class TestUnsupportedNode:
    @pytest.mark.parametrize("state", [{}, {"classification_reasoning": "off topic"}])
    def test_returns_an_answer_without_calling_any_model(self, state):
        from hybrid_agent.graph.paths import unsupported_node

        update = unsupported_node(state)
        assert update["answer"]
        assert len(update["trail"]) == 1
