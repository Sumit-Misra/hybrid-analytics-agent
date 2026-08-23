"""Server-sent events for /ask/stream.

Why SSE rather than polling: LangGraph already yields one update per node
as the graph advances, so the endpoint is a thin adapter over a generator
that exists. Polling would require inventing a job store, a TTL and a
cleanup path to re-expose state the framework is already handing us.

Two stream modes are requested together. "updates" gives per-node deltas,
which become the stage events. "values" gives the full state after each
step, and the last one is the final state used to build the response.
Accumulating the updates by hand instead would mean reimplementing the
trail reducer and getting it subtly wrong.

The generator is deliberately sync. graph.stream() blocks, and Starlette
runs sync generators in a threadpool; an async generator wrapping blocking
calls would stall the event loop for every other request.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator

from hybrid_agent.api.logging_config import log_event
from hybrid_agent.api.response_builder import build_ask_response
from hybrid_agent.graph.build import build_graph

logger = logging.getLogger("hybrid_agent.api.streaming")


def _event(name: str, payload: dict) -> str:
    """One SSE frame. The blank line terminates the event."""
    return f"event: {name}\ndata: {json.dumps(payload, default=str)}\n\n"


def stream_answer(
    question: str,
    request_id: str,
    include_rows: bool = True,
) -> Iterator[str]:
    started = time.perf_counter()

    def elapsed() -> int:
        return int((time.perf_counter() - started) * 1000)

    yield _event("start", {"request_id": request_id, "question": question})

    final_state: dict = {}
    stage_index = 0

    try:
        for mode, payload in build_graph().stream(
            {
                "question": question,
                "trail": [],
                "recovery_count": 0,
                "sql_regenerations": 0,
            },
            stream_mode=["updates", "values"],
        ):
            if mode == "values":
                final_state = payload
                continue

            for node, update in payload.items():
                stage_index += 1
                steps = update.get("trail") or []
                detail = steps[0].detail if steps else ""
                data = steps[0].data if steps else {}

                yield _event(
                    "stage",
                    {
                        "index": stage_index,
                        "node": node,
                        "detail": detail,
                        "data": data,
                        "elapsed_ms": elapsed(),
                        "route": str(update.get("route", ""))
                        or str(final_state.get("route", "")),
                    },
                )

    except Exception as error:  # noqa: BLE001 - reported to the client
        logger.exception("stream_failed")
        yield _event(
            "error",
            {
                "request_id": request_id,
                "error": f"{type(error).__name__}",
                "elapsed_ms": elapsed(),
            },
        )
        return

    total_ms = elapsed()
    response = build_ask_response(
        final_state,
        question=question,
        request_id=request_id,
        elapsed_ms=total_ms,
        include_trail=True,
        include_rows=include_rows,
    )

    # Structured fields only, never the answer text.
    log_event(
        logger,
        "stream_completed",
        route=str(final_state.get("route")),
        elapsed_ms=total_ms,
        stages=stage_index,
        recovery_count=final_state.get("recovery_count", 0),
        sql_regenerations=final_state.get("sql_regenerations", 0),
    )

    yield _event("done", response.model_dump(mode="json"))
