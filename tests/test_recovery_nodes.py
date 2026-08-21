"""Recovery bookkeeping nodes.

These record a reroute; the path node that follows does the work. They are
pure functions, so this covers the counter, the reason codes, and the trail
without depending on a model routing a particular question a particular
way.
"""

from hybrid_agent.graph.routing import recover_to_rag_node, recover_to_sql_node
from hybrid_agent.graph.state import MAX_RECOVERIES, RecoveryReason


class TestRecoveryToRag:
    def test_increments_the_counter(self):
        assert recover_to_rag_node({"recovery_count": 0})["recovery_count"] == 1

    def test_records_why(self):
        update = recover_to_rag_node({"sql_reasoning": "no such column"})
        assert RecoveryReason.SQL_NOT_ANSWERABLE.value in update["recovery_reasons"]
        assert update["trail"][0].data["sql_reasoning"] == "no such column"

    def test_appends_one_trail_step(self):
        update = recover_to_rag_node({})
        assert len(update["trail"]) == 1
        assert update["trail"][0].node == "recover"


class TestRecoveryToSql:
    def test_increments_the_counter(self):
        assert recover_to_sql_node({"recovery_count": 0})["recovery_count"] == 1

    def test_records_why(self):
        update = recover_to_sql_node({"rag_caveat": "context did not answer it"})
        assert RecoveryReason.RAG_NOT_GROUNDED.value in update["recovery_reasons"]


class TestReasonsAccumulate:
    def test_a_second_reroute_keeps_the_first_reason(self):
        """The trail must show the whole sequence, not just the last step."""
        first = recover_to_rag_node({"recovery_count": 0, "recovery_reasons": []})
        second = recover_to_sql_node(
            {
                "recovery_count": first["recovery_count"],
                "recovery_reasons": first["recovery_reasons"],
            }
        )
        assert second["recovery_reasons"] == [
            RecoveryReason.SQL_NOT_ANSWERABLE.value,
            RecoveryReason.RAG_NOT_GROUNDED.value,
        ]
        assert second["recovery_count"] == 2

    def test_the_cap_is_reachable(self):
        """A single reroute hits the cap, which is the configured limit."""
        assert recover_to_rag_node({"recovery_count": 0})["recovery_count"] == (
            MAX_RECOVERIES
        )
