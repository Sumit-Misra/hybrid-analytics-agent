"""Routing and recovery edges.

Every function here is a pure map from state to a node name. No model
calls, no database access, no side effects. Three consequences that matter:

  Routing is testable with a plain dict, with no API cost, so recovery
  behaviour is covered by the fast test suite rather than the llm one.

  Every input to a routing decision is present in state, and therefore in
  the decision trail. A wrong route can be explained after the fact.

  Control flow lives in the graph rather than inside nodes. The recovery
  path appears in a rendered diagram because it is a real edge.

Recovery is capped at MAX_RECOVERIES. If SQL cannot answer and RAG is not
grounded, a third attempt costs two more model calls to reach the same
refusal. An honest failure beats an expensive one.
"""

from __future__ import annotations

from hybrid_agent.graph.state import (
    MAX_RECOVERIES,
    AgentState,
    DecisionStep,
    RecoveryReason,
    Route,
)

MAX_SQL_REGENERATIONS = 1


def route_after_classification(state: AgentState) -> str:
    """Send the question to the path the classifier chose."""
    route = state["route"]
    if route is Route.SQL:
        return "sql"
    if route is Route.RAG:
        return "rag"
    if route is Route.HYBRID:
        return "hybrid_sql"
    return "unsupported"


def route_after_sql(state: AgentState) -> str:
    """Decide what follows the SQL path.

    Four outcomes, three responses. The distinction between a wrong path
    and a bad query is the important one: rerouting a failed query to RAG
    is nonsense, because RAG cannot compute a number.
    """
    if not state.get("sql_answerable", True):
        if state.get("recovery_count", 0) < MAX_RECOVERIES:
            return "recover_to_rag"
        return "compose"

    if state.get("sql_error"):
        if state.get("sql_regenerations", 0) < MAX_SQL_REGENERATIONS:
            return "regenerate_sql"
        return "compose"

    # An empty result set is NOT a recovery trigger. "No RTGS failures last
    # week" is a true and useful answer. Rerouting here would turn a
    # correct negative result into a search for any path that produces
    # prose, which is confabulation.
    return "compose"


def route_after_rag(state: AgentState) -> str:
    """Decide what follows the RAG path."""
    if not state.get("rag_grounded", True):
        if state.get("recovery_count", 0) < MAX_RECOVERIES:
            return "recover_to_sql"
        return "compose"
    return "compose"


def route_after_hybrid_sql(state: AgentState) -> str:
    """Decide what follows the SQL leg of a hybrid question.

    A SQL failure here is not a routing error: the classifier already
    established that documentation is wanted too, so there is nothing to
    reroute to. But a broken query is still repairable, and an earlier
    version conflated "do not reroute" with "do not repair" — it sent a
    failed query straight to documentation, losing the figures entirely.

    Regeneration therefore applies on both paths, under the same cap. A
    question the SQL path declines outright still continues, because the
    documentation half of the answer remains worth producing.
    """
    if (
        state.get("sql_error")
        and state.get("sql_regenerations", 0) < MAX_SQL_REGENERATIONS
    ):
        return "regenerate_hybrid_sql"
    return "hybrid_rag"


def recover_to_rag_node(state: AgentState) -> dict:
    """Record the reroute. The RAG node itself does the work."""
    return {
        "recovery_count": state.get("recovery_count", 0) + 1,
        "recovery_reasons": [
            *state.get("recovery_reasons", []),
            RecoveryReason.SQL_NOT_ANSWERABLE.value,
        ],
        "trail": [
            DecisionStep(
                node="recover",
                detail="SQL path reported it could not answer; rerouting to RAG",
                data={
                    "reason": RecoveryReason.SQL_NOT_ANSWERABLE.value,
                    "sql_reasoning": state.get("sql_reasoning", ""),
                    "recovery_count": state.get("recovery_count", 0) + 1,
                },
            )
        ],
    }


def recover_to_sql_node(state: AgentState) -> dict:
    return {
        "recovery_count": state.get("recovery_count", 0) + 1,
        "recovery_reasons": [
            *state.get("recovery_reasons", []),
            RecoveryReason.RAG_NOT_GROUNDED.value,
        ],
        "trail": [
            DecisionStep(
                node="recover",
                detail="RAG path was not grounded; rerouting to SQL",
                data={
                    "reason": RecoveryReason.RAG_NOT_GROUNDED.value,
                    "rag_caveat": state.get("rag_caveat", ""),
                    "recovery_count": state.get("recovery_count", 0) + 1,
                },
            )
        ],
    }


def regenerate_sql_node(state: AgentState) -> dict:
    """Retry SQL with the database error in context.

    A failed query on the right path is a different problem from a wrong
    path, and gets a different remedy. Reached from both the standalone
    and hybrid legs; the trail records which, so a reader can tell a
    single-path retry from a hybrid one.
    """
    node_name = (
        "regenerate_hybrid_sql"
        if state.get("route") is Route.HYBRID
        else "regenerate_sql"
    )
    from hybrid_agent.sql_path.execute import execute_sql
    from hybrid_agent.sql_path.generate import generate_sql

    error = state.get("sql_error", "")
    retry_question = (
        f"{state['question']}\n\n"
        f"A previous attempt produced this SQL:\n{state.get('sql_query', '')}\n\n"
        f"It failed with: {error}\n"
        f"Write a corrected query."
    )

    generated = generate_sql(retry_question)
    regenerations = state.get("sql_regenerations", 0) + 1

    if not generated.answerable:
        return {
            "sql_regenerations": regenerations,
            "trail": [
                DecisionStep(
                    node=node_name,
                    detail="regeneration declined the question",
                    data={"reasoning": generated.reasoning},
                )
            ],
        }

    result = execute_sql(generated.sql)

    if not result.ok:
        return {
            "sql_regenerations": regenerations,
            "sql_error": result.error,
            "trail": [
                DecisionStep(
                    node=node_name,
                    detail=f"regenerated query also failed: {result.error[:60]}",
                    data={"error": result.error},
                )
            ],
        }

    return {
        "sql_regenerations": regenerations,
        "sql_query": generated.sql,
        "sql_columns": result.columns,
        "sql_rows": result.rows,
        "sql_row_count": result.row_count,
        "sql_error": "",
        "trail": [
            DecisionStep(
                node=node_name,
                detail=f"regenerated query succeeded, {result.row_count} rows",
                data={"row_count": result.row_count},
            )
        ],
    }
