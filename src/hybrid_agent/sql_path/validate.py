"""Shallow validation of generated SQL.

This is a fast outer layer, not the security boundary. The guarantee is
the Postgres role: haa_readonly holds SELECT only, opens every transaction
read-only, and carries a statement timeout. Validation exists to fail
early with a clear message rather than opening a connection for a query
that was never going to be allowed.

Deliberately not a SQL parser. A partial parser invites false confidence,
and anything it misses the role rejects anyway.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_ROWS = 500

FORBIDDEN_KEYWORDS = (
    "insert", "update", "delete", "drop", "create", "alter", "truncate",
    "grant", "revoke", "copy", "vacuum", "reindex", "cluster", "call",
    "do", "execute", "prepare", "listen", "notify", "lock", "set",
    "begin", "commit", "rollback", "savepoint", "refresh", "import",
)

# pg_read_file and friends can reach the filesystem from inside a SELECT.
FORBIDDEN_FUNCTIONS = (
    "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file",
    "lo_import", "lo_export", "dblink", "pg_sleep",
)


@dataclass
class ValidationResult:
    ok: bool
    reason: str = ""
    sql: str = ""


def _strip_trailing_semicolons(sql: str) -> str:
    return sql.rstrip().rstrip(";").rstrip()


def validate_sql(sql: str) -> ValidationResult:
    candidate = _strip_trailing_semicolons(sql.strip())

    if not candidate:
        return ValidationResult(False, "empty query")

    if "--" in candidate or "/*" in candidate:
        return ValidationResult(
            False, "comment markers are not allowed in generated SQL"
        )

    if ";" in candidate:
        return ValidationResult(False, "only a single statement is allowed")

    lowered = candidate.lower()

    if not re.match(r"^\s*(select|with)\b", lowered):
        return ValidationResult(False, "query must begin with SELECT or WITH")

    for keyword in FORBIDDEN_KEYWORDS:
        if re.search(rf"(?<![a-z_]){keyword}(?![a-z_])", lowered):
            return ValidationResult(False, f"forbidden keyword: {keyword}")

    for function in FORBIDDEN_FUNCTIONS:
        if function in lowered:
            return ValidationResult(False, f"forbidden function: {function}")

    return ValidationResult(True, sql=candidate)


def apply_row_cap(sql: str, limit: int = MAX_ROWS) -> str:
    """Cap rows structurally rather than trusting the model's own LIMIT.

    The prompt asks for a LIMIT, so the model usually adds one, but 'asked
    for' is not 'guaranteed'. Wrapping makes the cap independent of what
    was generated. An inner LIMIT smaller than this one still wins.
    """
    return f"SELECT * FROM (\n{sql}\n) AS capped_result LIMIT {limit}"
