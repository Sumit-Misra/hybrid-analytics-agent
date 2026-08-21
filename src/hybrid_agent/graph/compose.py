"""Answer composition, including hybrid reconciliation.

Reconciliation is not concatenation. Two paths can disagree: SQL reports a
spike in one code while retrieval returns documentation for a neighbouring
one. Joined with a blank line, that reads as a single fluent answer
asserting two incompatible things, and nothing surfaces the conflict.

This node therefore checks agreement before writing, and reports a
mismatch when it finds one. It also labels partial answers as partial: a
hybrid question answered from half the evidence, presented as complete, is
the same silent failure in a different shape.
"""

from __future__ import annotations

from functools import lru_cache

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from hybrid_agent.config import get_settings
from hybrid_agent.graph.state import AgentState, DecisionStep, Route

MAX_ROWS_IN_PROMPT = 25


class Reconciliation(BaseModel):
    answer: str = Field(
        description=(
            "The combined answer. Lead with the figures, then the "
            "explanation. Cite documentation claims with [n]."
        )
    )
    sources_agree: bool = Field(
        description=(
            "False when the query results and the documentation describe "
            "different things, for example when the data concerns one "
            "response code and the documentation concerns another."
        )
    )
    disagreement: str = Field(
        default="",
        description="What conflicts, when sources_agree is false.",
    )
    is_partial: bool = Field(
        description="True when only one of the two paths produced usable output."
    )


SYSTEM_PROMPT = """\
You combine a SQL result with retrieved documentation into one answer.

YOUR FIRST TASK IS TO CHECK AGREEMENT
Before writing, compare the two inputs. Do the query results and the \
documentation concern the same response codes, the same rails, the same \
subject? If the data reports one code and the documentation explains a \
different one, set sources_agree to false and say so in disagreement. Do \
not paper over a mismatch with fluent prose.

WRITING THE ANSWER
- Lead with the figures. Quote them exactly as given; never round, \
recompute, or estimate.
- Then explain what they mean, using only the documentation provided.
- Cite documentation claims as [1], [2], matching the numbered blocks.
- Do not add advice that appears in neither input.
- Four to eight sentences.

PARTIAL ANSWERS
If one input is missing or empty, answer from the other and set \
is_partial to true. Say plainly what is missing: "the data shows X, but \
no documentation was found explaining it" is a better answer than a \
confident half-answer that hides the gap.

EMPTY RESULTS
An empty query result is a real finding, not an error. If the data shows \
no matching transactions, say so directly. Do not speculate about why.\
"""

PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", SYSTEM_PROMPT),
        (
            "human",
            "QUESTION\n{question}\n\n"
            "SQL RESULT\n{sql_block}\n\n"
            "DOCUMENTATION\n{rag_block}",
        ),
    ]
)


@lru_cache(maxsize=1)
def build_reconciler():
    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.openai_chat_model,
        temperature=0,
        api_key=settings.openai_api_key,
    )
    return PROMPT | llm.with_structured_output(Reconciliation)


def format_sql_block(state: AgentState) -> str:
    if not state.get("sql_answerable", False):
        return f"NOT AVAILABLE: {state.get('sql_reasoning', 'no result')}"
    if state.get("sql_error"):
        return f"QUERY FAILED: {state['sql_error']}"

    columns = state.get("sql_columns") or []
    rows = state.get("sql_rows") or []
    if not rows:
        return "NO MATCHING ROWS. The query ran successfully and returned nothing."

    lines = [" | ".join(columns)]
    for row in rows[:MAX_ROWS_IN_PROMPT]:
        lines.append(" | ".join("NULL" if v is None else str(v) for v in row))
    if len(rows) > MAX_ROWS_IN_PROMPT:
        lines.append(f"... {len(rows) - MAX_ROWS_IN_PROMPT} more rows")
    return "\n".join(lines)


def format_rag_block(state: AgentState) -> str:
    if not state.get("rag_grounded", False):
        return f"NOT AVAILABLE: {state.get('rag_caveat', 'no grounded documentation')}"

    citations = state.get("rag_citations") or []
    lines = [state.get("rag_answer", "")]
    for citation in citations:
        lines.append(
            f"[{citation['index']}] {citation['title']} "
            f"({citation['source_name']}, {citation['provenance']}) "
            f"{citation['rail']}/{citation['response_code']}"
        )
    return "\n".join(lines)


def _caveats(state: AgentState) -> list[str]:
    caveats = []
    if state.get("rag_used_synthetic"):
        from hybrid_agent.rag_path.answer import SYNTHETIC_DISCLOSURE

        caveats.append(SYNTHETIC_DISCLOSURE)
    if state.get("sql_resolved_ambiguity"):
        caveats.append(state["sql_resolved_ambiguity"])
    if state.get("rag_caveat") and state.get("rag_grounded"):
        caveats.append(state["rag_caveat"])
    if state.get("recovery_count", 0):
        caveats.append(
            "The initial routing was corrected during processing; see the "
            "decision trail."
        )
    if state.get("sql_regenerations", 0):
        caveats.append(
            "The first generated query failed and was rewritten before it "
            "succeeded; see the decision trail."
        )
    # rag_caveat may already contain the synthetic disclosure, appended by
    # the RAG path. Deduplicate while preserving order.
    return list(dict.fromkeys(c for c in caveats if c))


def compose_node(state: AgentState) -> dict:
    """Produce the final answer from whichever paths ran."""
    has_sql = bool(
        state.get("sql_answerable") and not state.get("sql_error")
    )
    has_rag = bool(state.get("rag_grounded"))
    caveats = _caveats(state)

    if not has_sql and not has_rag:
        reasons = []
        if state.get("sql_reasoning"):
            reasons.append(f"Data: {state['sql_reasoning']}")
        if state.get("sql_error"):
            reasons.append(f"Query error: {state['sql_error']}")
        if state.get("rag_caveat"):
            reasons.append(f"Documentation: {state['rag_caveat']}")

        return {
            "answer": (
                "I could not answer this question. "
                + " ".join(reasons)
            ),
            "answer_caveats": caveats,
            "trail": [
                DecisionStep(
                    node="compose",
                    detail="no path produced a usable result",
                    data={"reasons": reasons},
                )
            ],
        }

    # Single-path answers need no reconciliation, so skip the model call.
    if has_sql and not has_rag and state.get("route") is not Route.HYBRID:
        return {
            "answer": format_sql_block(state),
            "answer_caveats": caveats,
            "trail": [
                DecisionStep(node="compose", detail="composed from SQL result only")
            ],
        }

    if has_rag and not has_sql and state.get("route") is not Route.HYBRID:
        return {
            "answer": state.get("rag_answer", ""),
            "answer_caveats": caveats,
            "trail": [
                DecisionStep(node="compose", detail="composed from documentation only")
            ],
        }

    result = build_reconciler().invoke(
        {
            "question": state["question"],
            "sql_block": format_sql_block(state),
            "rag_block": format_rag_block(state),
        }
    )

    if not result.sources_agree and result.disagreement:
        caveats.append(f"Sources disagree: {result.disagreement}")
    if result.is_partial:
        caveats.append(
            "This answer draws on only one of the two evidence sources."
        )

    return {
        "answer": result.answer,
        "answer_caveats": caveats,
        "trail": [
            DecisionStep(
                node="compose",
                detail=(
                    f"reconciled two sources"
                    f"{'' if result.sources_agree else ' WITH DISAGREEMENT'}"
                    f"{' (partial)' if result.is_partial else ''}"
                ),
                data={
                    "sources_agree": result.sources_agree,
                    "is_partial": result.is_partial,
                    "disagreement": result.disagreement,
                },
            )
        ],
    }
