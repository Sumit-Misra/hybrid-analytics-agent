"""Path nodes: call an existing chain, record its outcome in state.

Deliberately thin. Any decision made inside a node is invisible to the
graph and cannot be tested by inspecting the trail, so routing and
recovery logic belongs in edges, not here.

Each node records the flag its chain reports — answerable for SQL,
grounded for RAG. Those flags are what the recovery edge reads, and they
are the reason the router can tell "this path failed" from "this was the
wrong path".
"""

from __future__ import annotations

from hybrid_agent.graph.state import AgentState, DecisionStep
from hybrid_agent.rag_path.answer import answer_question
from hybrid_agent.sql_path.execute import execute_sql
from hybrid_agent.sql_path.generate import generate_sql


def _run_sql(question: str, node_name: str) -> dict:
    generated = generate_sql(question)

    if not generated.answerable:
        return {
            "sql_answerable": False,
            "sql_reasoning": generated.reasoning,
            "trail": [
                DecisionStep(
                    node=node_name,
                    detail="SQL path declined: not answerable from the schema",
                    data={"reasoning": generated.reasoning},
                )
            ],
        }

    result = execute_sql(generated.sql)

    if not result.ok:
        return {
            "sql_answerable": True,
            "sql_query": generated.sql,
            "sql_reasoning": generated.reasoning,
            "sql_error": result.error,
            "trail": [
                DecisionStep(
                    node=node_name,
                    detail=f"SQL execution failed: {result.error[:80]}",
                    data={"error": result.error, "sql": generated.sql},
                )
            ],
        }

    return {
        "sql_answerable": True,
        "sql_query": generated.sql,
        "sql_reasoning": generated.reasoning,
        "sql_resolved_ambiguity": generated.resolved_ambiguity,
        "sql_columns": result.columns,
        "sql_rows": result.rows,
        "sql_row_count": result.row_count,
        "sql_error": "",
        "trail": [
            DecisionStep(
                node=node_name,
                detail=f"SQL returned {result.row_count} rows in {result.elapsed_ms}ms",
                data={"sql": generated.sql, "row_count": result.row_count},
            )
        ],
    }


def sql_node(state: AgentState) -> dict:
    return _run_sql(state["question"], "sql")


def hybrid_sql_node(state: AgentState) -> dict:
    """Ask SQL only the quantitative half of a hybrid question."""
    return _run_sql(state.get("sql_focus") or state["question"], "hybrid_sql")


def _run_rag(question: str, node_name: str) -> dict:
    result = answer_question(question)

    citations = [
        {
            "index": index,
            "title": result.chunks[index - 1].title,
            "source_name": result.chunks[index - 1].source_name,
            "source_url": result.chunks[index - 1].source_url,
            "provenance": result.chunks[index - 1].provenance,
            "rail": result.chunks[index - 1].rail,
            "response_code": result.chunks[index - 1].response_code,
        }
        for index in result.cited_sources
    ]

    if not result.grounded:
        return {
            "rag_grounded": False,
            "rag_caveat": result.caveat,
            "rag_citations": [],
            "rag_used_synthetic": False,
            "trail": [
                DecisionStep(
                    node=node_name,
                    detail="RAG path declined: retrieved context did not answer it",
                    data={
                        "caveat": result.caveat,
                        "chunks_retrieved": len(result.chunks),
                    },
                )
            ],
        }

    return {
        "rag_grounded": True,
        "rag_answer": result.answer,
        "rag_caveat": result.caveat,
        "rag_citations": citations,
        "rag_used_synthetic": result.used_synthetic,
        "trail": [
            DecisionStep(
                node=node_name,
                detail=(
                    f"RAG answered from {len(citations)} sources"
                    f"{' including synthetic' if result.used_synthetic else ''}"
                ),
                data={
                    "citation_count": len(citations),
                    "used_synthetic": result.used_synthetic,
                    "invalid_citations": result.invalid_citations,
                },
            )
        ],
    }


def rag_node(state: AgentState) -> dict:
    return _run_rag(state["question"], "rag")


# A question asking which code is worst has one subject, however many
# rows the query happens to return. Conditioning on several turns a
# focused documentation lookup into an incoherent multi-subject one.
SUPERLATIVE_MARKERS = (
    "most", "highest", "worst", "biggest", "largest", "top",
    "spiked", "greatest", "maximum", "peak",
)
MAX_CODES_WITHOUT_SUPERLATIVE = 2


def _codes_from_sql_result(state: AgentState) -> list[str]:
    """Pull (rail, code) pairs out of whatever the SQL leg returned.

    How many to take depends on the question, not on the row count. The
    generated query's LIMIT is non-deterministic -- the same question has
    produced both LIMIT 1 and LIMIT 10 -- so keying off row count makes
    retrieval quality vary run to run for no good reason.
    """
    columns = [c.lower() for c in (state.get("sql_columns") or [])]
    rows = state.get("sql_rows") or []
    if not rows or "response_code" not in columns:
        return []

    code_index = columns.index("response_code")
    rail_index = columns.index("rail") if "rail" in columns else None

    question = (state.get("question") or "").lower()
    is_superlative = any(marker in question for marker in SUPERLATIVE_MARKERS)
    take = 1 if is_superlative else MAX_CODES_WITHOUT_SUPERLATIVE

    found: list[str] = []
    for row in rows[:take]:
        code = row[code_index]
        if code is None:
            continue
        rail = row[rail_index] if rail_index is not None else None
        label = f"{rail} response code {code}" if rail else f"response code {code}"
        if label not in found:
            found.append(label)
    return found


def hybrid_rag_node(state: AgentState) -> dict:
    """Ask documentation the explanatory half, conditioned on the SQL leg.

    The explanatory half of a hybrid question depends on the quantitative
    answer: "what causes it?" has no referent until the query has run. At
    classification time rag_focus can only be phrased generally, and a
    general phrasing retrieves the wrong codes.

    This is why the hybrid path is sequential rather than parallel.
    Running both legs concurrently would be roughly twice as fast and
    would make this conditioning impossible.
    """
    question = state.get("rag_focus") or state["question"]
    codes = _codes_from_sql_result(state)

    if codes:
        question = (
            f"{question} Specifically, what do these mean and what causes "
            f"them: {', '.join(codes)}?"
        )

    update = _run_rag(question, "hybrid_rag")
    update["trail"][0].data["conditioned_on"] = codes
    if codes:
        update["trail"][0].detail += f", conditioned on {', '.join(codes)}"
    return update


def unsupported_node(state: AgentState) -> dict:
    """Terminal node for questions outside the system's subject matter."""
    reason = state.get("classification_reasoning", "")
    return {
        "answer": (
            "I can only answer questions about payment transaction data or "
            "payment scheme documentation. This question falls outside both."
        ),
        "unsupported_reason": reason,
        "trail": [
            DecisionStep(
                node="unsupported",
                detail="question is outside the system's subject matter",
                data={"reasoning": reason},
            )
        ],
    }
