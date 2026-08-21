"""Execute validated SQL on the least-privilege connection."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from hybrid_agent.db import get_readonly_engine
from hybrid_agent.sql_path.validate import MAX_ROWS, apply_row_cap, validate_sql


@dataclass
class ExecutionResult:
    ok: bool
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    row_count: int = 0
    truncated: bool = False
    elapsed_ms: int = 0
    error: str = ""
    executed_sql: str = ""


def execute_sql(sql: str) -> ExecutionResult:
    validation = validate_sql(sql)
    if not validation.ok:
        return ExecutionResult(ok=False, error=f"validation failed: {validation.reason}")

    capped = apply_row_cap(validation.sql)
    started = time.perf_counter()

    try:
        with get_readonly_engine().connect() as conn:
            result = conn.execute(text(capped))
            columns = list(result.keys())
            rows = result.fetchall()
    except DBAPIError as error:
        # Surface the database's own message: it is more useful for
        # regeneration than a generic failure string.
        original = getattr(error, "orig", error)
        return ExecutionResult(
            ok=False,
            error=str(original).strip().splitlines()[0],
            executed_sql=capped,
            elapsed_ms=int((time.perf_counter() - started) * 1000),
        )
    except SQLAlchemyError as error:
        return ExecutionResult(ok=False, error=str(error), executed_sql=capped)

    return ExecutionResult(
        ok=True,
        columns=columns,
        rows=[tuple(row) for row in rows],
        row_count=len(rows),
        truncated=len(rows) >= MAX_ROWS,
        elapsed_ms=int((time.perf_counter() - started) * 1000),
        executed_sql=capped,
    )


def format_rows(result: ExecutionResult, max_rows: int = 20) -> str:
    """Render results as text for an LLM to read.

    Pipe-delimited rather than JSON: fewer tokens, and the tabular shape
    reads more naturally in a prompt.
    """
    if not result.ok:
        return f"ERROR: {result.error}"
    if not result.rows:
        return "No rows returned."

    lines = [" | ".join(result.columns)]
    for row in result.rows[:max_rows]:
        lines.append(" | ".join("NULL" if v is None else str(v) for v in row))

    if result.row_count > max_rows:
        lines.append(f"... {result.row_count - max_rows} more rows")
    if result.truncated:
        lines.append(f"(results capped at {MAX_ROWS} rows)")

    return "\n".join(lines)


def run_question(question: str) -> dict[str, Any]:
    """Generate, validate, and execute in one call."""
    from hybrid_agent.sql_path.generate import generate_sql

    generated = generate_sql(question)
    if not generated.answerable:
        return {
            "answerable": False,
            "reasoning": generated.reasoning,
            "result": None,
        }

    result = execute_sql(generated.sql)
    return {
        "answerable": True,
        "reasoning": generated.reasoning,
        "resolved_ambiguity": generated.resolved_ambiguity,
        "sql": generated.sql,
        "result": result,
    }
