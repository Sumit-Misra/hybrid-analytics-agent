"""Request and response models for the API.

The response carries evidence alongside the answer. For a system that
routes between paths, how an answer was produced is part of the answer:
which path ran, what it cited, whether the sources agreed, and whether the
initial routing was corrected. A bare answer string would hide all of it.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    include_trail: bool = Field(
        default=True,
        description=(
            "Include the decision trail. On by default: the routing is part "
            "of the answer, not debug output."
        ),
    )
    include_rows: bool = Field(
        default=True, description="Include raw query result rows."
    )


class Citation(BaseModel):
    index: int
    title: str
    source_name: str
    source_url: str | None = None
    provenance: str = Field(
        description="PUBLIC for published documentation, SYNTHETIC for an authored runbook."
    )
    rail: str | None = None
    response_code: str | None = None


class SqlDetail(BaseModel):
    query: str = Field(description="The generated SQL, so a reader can verify it.")
    columns: list[str] = []
    rows: list[list[Any]] = []
    row_count: int = 0
    error: str = ""


class TrailStep(BaseModel):
    node: str
    detail: str
    data: dict[str, Any] = {}


class AskResponse(BaseModel):
    request_id: str
    question: str
    answer: str
    route: str
    caveats: list[str] = []
    citations: list[Citation] = []
    sql: SqlDetail | None = None
    recovery_count: int = 0
    sql_regenerations: int = 0
    trail: list[TrailStep] = []
    elapsed_ms: int = 0


class HealthResponse(BaseModel):
    status: str
    database: str
    transactions: int
    doc_chunks: int
    embedded_chunks: int
