"""Graph assembly.

The structure is the control flow. Every routing and recovery decision is
an edge, so the compiled graph renders as a diagram that matches what the
code actually does.
"""

from __future__ import annotations

from functools import lru_cache

from langgraph.graph import END, START, StateGraph

from hybrid_agent.graph.classify import classify_node
from hybrid_agent.graph.compose import compose_node
from hybrid_agent.graph.paths import (
    hybrid_rag_node,
    hybrid_sql_node,
    rag_node,
    sql_node,
    unsupported_node,
)
from hybrid_agent.graph.routing import (
    recover_to_rag_node,
    recover_to_sql_node,
    regenerate_sql_node,
    route_after_classification,
    route_after_hybrid_sql,
    route_after_rag,
    route_after_sql,
)
from hybrid_agent.graph.state import AgentState


@lru_cache(maxsize=1)
def build_graph():
    graph = StateGraph(AgentState)

    graph.add_node("classify", classify_node)
    graph.add_node("sql", sql_node)
    graph.add_node("rag", rag_node)
    graph.add_node("unsupported", unsupported_node)
    graph.add_node("compose", compose_node)

    # Hybrid nodes wrap the same chains but pass the decomposed focus
    # question, because each path refuses the other's clause.
    graph.add_node("hybrid_sql", hybrid_sql_node)
    graph.add_node("hybrid_rag", hybrid_rag_node)

    graph.add_node("recover_to_rag", recover_to_rag_node)
    graph.add_node("recover_to_sql", recover_to_sql_node)
    graph.add_node("regenerate_sql", regenerate_sql_node)
    # Same repair, reached from the hybrid leg. A separate node so the
    # trail distinguishes a standalone retry from a hybrid one.
    graph.add_node("regenerate_hybrid_sql", regenerate_sql_node)

    graph.add_edge(START, "classify")

    graph.add_conditional_edges(
        "classify",
        route_after_classification,
        {
            "sql": "sql",
            "rag": "rag",
            "hybrid_sql": "hybrid_sql",
            "unsupported": "unsupported",
        },
    )

    graph.add_conditional_edges(
        "sql",
        route_after_sql,
        {
            "recover_to_rag": "recover_to_rag",
            "regenerate_sql": "regenerate_sql",
            "compose": "compose",
        },
    )

    graph.add_conditional_edges(
        "rag",
        route_after_rag,
        {"recover_to_sql": "recover_to_sql", "compose": "compose"},
    )

    # Recovery nodes only record the reroute; the path node does the work.
    graph.add_edge("recover_to_rag", "rag")
    graph.add_edge("recover_to_sql", "sql")

    # A regenerated query goes straight to compose. Re-entering the router
    # here would allow a second regeneration and defeat the cap.
    graph.add_edge("regenerate_sql", "compose")

    graph.add_conditional_edges(
        "hybrid_sql",
        route_after_hybrid_sql,
        {
            "regenerate_hybrid_sql": "regenerate_hybrid_sql",
            "hybrid_rag": "hybrid_rag",
        },
    )
    # A repaired hybrid query continues to documentation rather than to
    # compose: the explanatory half of the answer is still needed.
    graph.add_edge("regenerate_hybrid_sql", "hybrid_rag")
    graph.add_edge("hybrid_rag", "compose")

    graph.add_edge("unsupported", END)
    graph.add_edge("compose", END)

    return graph.compile()


def ask(question: str) -> AgentState:
    return build_graph().invoke(
        {"question": question, "trail": [], "recovery_count": 0, "sql_regenerations": 0}
    )
