"""Builds the API response from graph state.

Shared by /ask and /ask/stream. Both must return identical bodies: if the
streaming endpoint shaped its result differently, the UI and the test
suite would be exercising two different contracts.
"""

from __future__ import annotations

from hybrid_agent.api.schemas import AskResponse, Citation, SqlDetail, TrailStep


def build_sql_detail(state: dict, include_rows: bool) -> SqlDetail | None:
    if not (state.get("sql_query") or state.get("sql_error")):
        return None
    return SqlDetail(
        query=state.get("sql_query", ""),
        columns=state.get("sql_columns") or [],
        rows=(
            [list(row) for row in (state.get("sql_rows") or [])]
            if include_rows
            else []
        ),
        row_count=state.get("sql_row_count", 0),
        error=state.get("sql_error", ""),
    )


def build_ask_response(
    state: dict,
    *,
    question: str,
    request_id: str,
    elapsed_ms: int,
    include_trail: bool = True,
    include_rows: bool = True,
) -> AskResponse:
    return AskResponse(
        request_id=request_id,
        question=question,
        answer=state.get("answer", ""),
        route=str(state.get("route", "")),
        caveats=state.get("answer_caveats") or [],
        citations=[Citation(**c) for c in (state.get("rag_citations") or [])],
        sql=build_sql_detail(state, include_rows),
        recovery_count=state.get("recovery_count", 0),
        sql_regenerations=state.get("sql_regenerations", 0),
        trail=(
            [
                TrailStep(node=s.node, detail=s.detail, data=s.data)
                for s in (state.get("trail") or [])
            ]
            if include_trail
            else []
        ),
        elapsed_ms=elapsed_ms,
    )
