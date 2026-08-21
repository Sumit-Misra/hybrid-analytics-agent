"""Graph state for the router.

LangGraph nodes receive state and return updates to it. Three decisions
shape this structure.

The recovery counter lives in state rather than in a Python loop because
conditional edges read state to choose the next node. Putting the cap here
makes it part of the graph's structure instead of hidden inside a node,
which is what stops the classic unbounded reroute loop.

The decision trail records every routing choice as it happens. Without it a
wrong route is undebuggable, and the recovery behaviour is invisible.

SQL and RAG results are kept separate rather than merged, so the
reconciliation node can attribute each claim in a hybrid answer back to
the path that produced it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Annotated, Any, TypedDict


class Route(StrEnum):
    SQL = "SQL"
    RAG = "RAG"
    HYBRID = "HYBRID"
    UNSUPPORTED = "UNSUPPORTED"


class RecoveryReason(StrEnum):
    """Why a reroute happened. Each maps to a different response."""

    SQL_NOT_ANSWERABLE = "sql_not_answerable"
    RAG_NOT_GROUNDED = "rag_not_grounded"
    SQL_EXECUTION_ERROR = "sql_execution_error"


@dataclass
class DecisionStep:
    """One entry in the decision trail."""

    node: str
    detail: str
    data: dict[str, Any] = field(default_factory=dict)


def append_steps(
    left: list[DecisionStep], right: list[DecisionStep]
) -> list[DecisionStep]:
    """Reducer: node updates append to the trail instead of replacing it."""
    return left + right


# Hard cap. If SQL says it cannot answer and RAG says it is not grounded,
# a third attempt is unlikely to succeed and costs two more model calls to
# produce the same failure. An honest refusal beats an expensive one.
MAX_RECOVERIES = 1


class AgentState(TypedDict, total=False):
    question: str

    route: Route
    # Populated for HYBRID only. Each path refuses the other's clause, so
    # a hybrid question is decomposed rather than broadcast.
    sql_focus: str
    rag_focus: str
    classification_reasoning: str
    classification_confidence: float

    sql_answerable: bool
    sql_query: str
    sql_reasoning: str
    sql_resolved_ambiguity: str
    sql_columns: list[str]
    sql_rows: list[tuple]
    sql_row_count: int
    sql_error: str

    rag_grounded: bool
    rag_answer: str
    rag_caveat: str
    rag_citations: list[dict[str, Any]]
    rag_used_synthetic: bool

    recovery_count: int
    recovery_reasons: list[str]
    # Counted separately from recovery_count: regenerating a failed query
    # on the correct path is a different remedy from switching paths.
    sql_regenerations: int

    answer: str
    answer_caveats: list[str]
    unsupported_reason: str

    trail: Annotated[list[DecisionStep], append_steps]
