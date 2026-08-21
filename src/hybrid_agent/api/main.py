"""FastAPI application.

Errors are mapped deliberately: a question the system cannot answer is a
200 with an explanation, not a 4xx. Refusing to answer is a successful
outcome of a working system, and returning an error status for it would
make a correct refusal indistinguishable from a broken service.
"""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from hybrid_agent.api.logging_config import (
    configure_logging,
    log_event,
    request_id_var,
)
from hybrid_agent.api.schemas import (
    AskRequest,
    AskResponse,
    Citation,
    HealthResponse,
    SqlDetail,
    TrailStep,
)
from hybrid_agent.graph.build import ask

configure_logging()
logger = logging.getLogger("hybrid_agent.api")

app = FastAPI(
    title="Hybrid Analytics Agent",
    description=(
        "Answers questions about payments data by routing between a "
        "text-to-SQL path, a documentation retrieval path, and a hybrid "
        "path that reconciles both."
    ),
    version="0.1.0",
)


@app.middleware("http")
async def attach_request_id(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    token = request_id_var.set(request_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
        response.headers["x-request-id"] = request_id
        # Logged inside the try, before the contextvar is reset. An
        # earlier version reset first and every http_request line carried
        # a request id of "-".
        log_event(
            logger,
            "http_request",
            path=request.url.path,
            method=request.method,
            status_code=response.status_code,
            elapsed_ms=int((time.perf_counter() - started) * 1000),
        )
        return response
    finally:
        request_id_var.reset(token)


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled_error")
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal error",
            "request_id": request_id_var.get(),
        },
    )


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    from sqlalchemy import text

    from hybrid_agent.db import get_readonly_engine

    try:
        with get_readonly_engine().connect() as conn:
            transactions = conn.execute(
                text("SELECT COUNT(*) FROM transactions")
            ).scalar_one()
            chunks = conn.execute(text("SELECT COUNT(*) FROM doc_chunks")).scalar_one()
            embedded = conn.execute(
                text("SELECT COUNT(embedding) FROM doc_chunks")
            ).scalar_one()
    except Exception as error:
        raise HTTPException(status_code=503, detail="database unavailable") from error

    return HealthResponse(
        status="ok",
        database="connected",
        transactions=transactions,
        doc_chunks=chunks,
        embedded_chunks=embedded,
    )


@app.post("/ask", response_model=AskResponse)
def ask_endpoint(payload: AskRequest) -> AskResponse:
    request_id = request_id_var.get()
    started = time.perf_counter()

    log_event(logger, "ask_received", question_length=len(payload.question))

    try:
        state = ask(payload.question)
    except Exception:
        logger.exception("graph_failed")
        raise HTTPException(status_code=500, detail="failed to process question") from None

    elapsed_ms = int((time.perf_counter() - started) * 1000)

    sql_detail = None
    if state.get("sql_query") or state.get("sql_error"):
        sql_detail = SqlDetail(
            query=state.get("sql_query", ""),
            columns=state.get("sql_columns") or [],
            rows=(
                [list(row) for row in (state.get("sql_rows") or [])]
                if payload.include_rows
                else []
            ),
            row_count=state.get("sql_row_count", 0),
            error=state.get("sql_error", ""),
        )

    # Structured fields only. Never the answer text or retrieved content.
    log_event(
        logger,
        "ask_completed",
        route=str(state.get("route")),
        elapsed_ms=elapsed_ms,
        recovery_count=state.get("recovery_count", 0),
        sql_regenerations=state.get("sql_regenerations", 0),
        sql_row_count=state.get("sql_row_count", 0),
        citation_count=len(state.get("rag_citations") or []),
        used_synthetic=bool(state.get("rag_used_synthetic")),
        trail_length=len(state.get("trail") or []),
    )

    return AskResponse(
        request_id=request_id,
        question=payload.question,
        answer=state.get("answer", ""),
        route=str(state.get("route", "")),
        caveats=state.get("answer_caveats") or [],
        citations=[Citation(**c) for c in (state.get("rag_citations") or [])],
        sql=sql_detail,
        recovery_count=state.get("recovery_count", 0),
        sql_regenerations=state.get("sql_regenerations", 0),
        trail=(
            [
                TrailStep(node=s.node, detail=s.detail, data=s.data)
                for s in (state.get("trail") or [])
            ]
            if payload.include_trail
            else []
        ),
        elapsed_ms=elapsed_ms,
    )
