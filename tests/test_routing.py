"""Routing and recovery decisions.

Edges are pure functions from state to a node name, so every branch here
is exercised with a plain dict: no API calls, no database, no cost. These
run in the default suite, which means recovery behaviour is covered on
every push rather than only when someone runs the llm suite.
"""

import pytest

from hybrid_agent.graph.routing import (
    route_after_classification,
    route_after_hybrid_sql,
    route_after_rag,
    route_after_sql,
)
from hybrid_agent.graph.state import MAX_RECOVERIES, Route


class TestInitialRouting:
    @pytest.mark.parametrize(
        "route,expected",
        [
            (Route.SQL, "sql"),
            (Route.RAG, "rag"),
            (Route.HYBRID, "hybrid_sql"),
            (Route.UNSUPPORTED, "unsupported"),
        ],
    )
    def test_each_route_reaches_its_node(self, route, expected):
        assert route_after_classification({"route": route}) == expected


class TestRecoveryFromSql:
    def test_unanswerable_sql_reroutes_to_rag(self):
        state = {"sql_answerable": False, "recovery_count": 0}
        assert route_after_sql(state) == "recover_to_rag"

    def test_recovery_is_capped(self):
        """Without a cap this is the classic unbounded agent loop."""
        state = {"sql_answerable": False, "recovery_count": MAX_RECOVERIES}
        assert route_after_sql(state) == "compose"

    def test_execution_error_regenerates_rather_than_rerouting(self):
        """A bad query on the right path is not a wrong path.

        Rerouting to RAG would be nonsense: RAG cannot compute a number.
        """
        state = {
            "sql_answerable": True,
            "sql_error": "column does not exist",
            "sql_regenerations": 0,
        }
        assert route_after_sql(state) == "regenerate_sql"

    def test_regeneration_is_also_capped(self):
        state = {
            "sql_answerable": True,
            "sql_error": "still broken",
            "sql_regenerations": 1,
        }
        assert route_after_sql(state) == "compose"

    def test_empty_result_does_not_trigger_recovery(self):
        """An empty result is often the correct answer.

        "No RTGS failures last week" is true and useful. Rerouting here
        would turn a correct negative into a hunt for any path that emits
        prose.
        """
        state = {"sql_answerable": True, "sql_row_count": 0, "sql_error": ""}
        assert route_after_sql(state) == "compose"

    def test_successful_query_composes(self):
        state = {"sql_answerable": True, "sql_row_count": 5, "sql_error": ""}
        assert route_after_sql(state) == "compose"


class TestRecoveryFromRag:
    def test_ungrounded_rag_reroutes_to_sql(self):
        assert route_after_rag({"rag_grounded": False, "recovery_count": 0}) == (
            "recover_to_sql"
        )

    def test_recovery_is_capped(self):
        state = {"rag_grounded": False, "recovery_count": MAX_RECOVERIES}
        assert route_after_rag(state) == "compose"

    def test_grounded_rag_composes(self):
        assert route_after_rag({"rag_grounded": True}) == "compose"


class TestHybridPath:
    def test_successful_leg_continues_to_documentation(self):
        state = {"sql_answerable": True, "sql_row_count": 3, "sql_error": ""}
        assert route_after_hybrid_sql(state) == "hybrid_rag"

    def test_declined_leg_still_continues(self):
        """Not a routing error: the documentation half is still wanted."""
        assert route_after_hybrid_sql({"sql_answerable": False}) == "hybrid_rag"

    def test_broken_query_is_repaired_before_continuing(self):
        """Do not reroute is not the same as do not repair.

        An earlier version sent a failed hybrid query straight to
        documentation, discarding the figures entirely.
        """
        state = {
            "sql_answerable": True,
            "sql_error": "aggregate functions are not allowed in WHERE",
            "sql_regenerations": 0,
        }
        assert route_after_hybrid_sql(state) == "regenerate_hybrid_sql"

    def test_hybrid_repair_shares_the_same_cap(self):
        state = {
            "sql_answerable": True,
            "sql_error": "still broken",
            "sql_regenerations": 1,
        }
        assert route_after_hybrid_sql(state) == "hybrid_rag"


class TestNoInfiniteLoops:
    def test_every_terminal_state_reaches_compose(self):
        """Whatever went wrong, the graph must terminate."""
        exhausted = [
            {"sql_answerable": False, "recovery_count": MAX_RECOVERIES},
            {"sql_answerable": True, "sql_error": "x", "sql_regenerations": 1},
            {"sql_answerable": True, "sql_error": "", "sql_row_count": 0},
        ]
        for state in exhausted:
            assert route_after_sql(state) == "compose"

        assert route_after_rag(
            {"rag_grounded": False, "recovery_count": MAX_RECOVERIES}
        ) == "compose"
