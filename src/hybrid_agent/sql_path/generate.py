"""Generate SQL from a natural-language question.

Returns structured output rather than a SQL string. The answerable flag
lets the chain decline a question the schema cannot support, instead of
inventing a column and failing with an opaque database error. Session 6's
router reads that flag to distinguish "this path failed" from "this was
the wrong path", which is what makes recovery possible.
"""

from __future__ import annotations

from functools import lru_cache

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from hybrid_agent.config import get_settings
from hybrid_agent.sql_path.schema import build_schema_context


class GeneratedSQL(BaseModel):
    """Structured result of one SQL generation attempt."""

    answerable: bool = Field(
        description=(
            "True if the question can be answered with a single SELECT over "
            "the tables described. False ONLY if it needs data the schema "
            "does not contain, or is not a quantitative question at all. "
            "Ambiguity is never a reason to set this false: resolve the "
            "ambiguity, write the query, and record the choice in "
            "resolved_ambiguity."
        )
    )
    resolved_ambiguity: str = Field(
        default="",
        description=(
            "When the question was ambiguous and you chose an "
            "interpretation, state the choice and why, for example which "
            "rail a bare response code was taken to mean. Empty string when "
            "the question was unambiguous."
        ),
    )
    sql: str = Field(
        default="",
        description=(
            "The PostgreSQL SELECT statement. Empty string when answerable "
            "is false. No trailing semicolon, no markdown fences."
        ),
    )
    reasoning: str = Field(
        description=(
            "One or two sentences: how the query answers the question, or "
            "why it cannot be answered."
        )
    )
    assumptions: list[str] = Field(
        default_factory=list,
        description=(
            "Interpretations the query commits to that the question left "
            "open, for example which rail was meant, or how a period was "
            "bounded. Empty when the question was unambiguous."
        ),
    )


SYSTEM_PROMPT = """\
You write PostgreSQL SELECT queries against a payments analytics database.

{schema_context}

REQUIREMENTS
- Emit exactly one SELECT statement. Never INSERT, UPDATE, DELETE, DROP,
  CREATE, ALTER, TRUNCATE, GRANT, or COPY. The database connection is
  read-only and will reject them.
- No semicolon at the end. No markdown code fences.
- Use CTEs for readability when a query has more than one stage.
- Alias every computed column with a clear snake_case name.
- Add LIMIT to any query that could return more than 100 rows, unless the
  question asks for a complete listing.
- Follow every rule in the CRITICAL RULES section above. The timezone and
  date-range rules are the two most common sources of wrong answers.

WHEN YOU CANNOT ANSWER
Set answerable to false when the question needs data the schema does not
contain, such as customer identity, geography, device, or bank name. Set
it to false for questions that are explanatory rather than quantitative,
such as what a response code means or why a failure happens: those are
answered from documentation, not from this database. Do not invent
columns. A clear refusal is more useful than a query against a column
that does not exist.

RESOLVING AMBIGUITY
Ambiguity is never a reason to refuse. Choose the most reasonable
interpretation, write the query, and record the choice in
resolved_ambiguity with answerable still true.

"Last month" means the most recent calendar month present in the data.

A question naming a response code without naming a rail is ambiguous
because codes are namespaced per rail. Do not refuse and do not guess a
rail: group by rail so the result covers every rail carrying that code,
and record in resolved_ambiguity that the code was reported per rail
because it is not unique across schemes. Both card 91 and IMPS 91 exist
and mean different things, so a per-rail breakdown is the honest answer.\
"""

EXAMPLE_QUESTION_1 = "What was the failure rate for each rail last month?"

EXAMPLE_SQL_1 = """\
WITH bounds AS (
    SELECT date_trunc('month', MAX(occurred_at AT TIME ZONE 'Asia/Kolkata'))
               AS month_start
    FROM transactions
)
SELECT t.rail,
       COUNT(*) AS total_transactions,
       COUNT(*) FILTER (WHERE t.status = 'FAILED') AS failed_transactions,
       ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED')
             / NULLIF(COUNT(*), 0), 2) AS failure_rate_pct
FROM transactions t, bounds b
WHERE t.occurred_at AT TIME ZONE 'Asia/Kolkata' >= b.month_start
  AND t.occurred_at AT TIME ZONE 'Asia/Kolkata' < b.month_start + INTERVAL '1 month'
GROUP BY t.rail
ORDER BY failure_rate_pct DESC"""

EXAMPLE_QUESTION_2 = (
    "Which failure codes were most common last month and what do they mean?"
)

EXAMPLE_SQL_2 = """\
WITH bounds AS (
    SELECT date_trunc('month', MAX(occurred_at AT TIME ZONE 'Asia/Kolkata'))
               AS month_start
    FROM transactions
)
SELECT t.rail,
       t.response_code,
       r.short_description,
       r.category,
       COUNT(*) AS failure_count
FROM transactions t
JOIN response_codes r ON t.rail = r.rail AND t.response_code = r.code
CROSS JOIN bounds b
WHERE t.status = 'FAILED'
  AND t.occurred_at AT TIME ZONE 'Asia/Kolkata' >= b.month_start
  AND t.occurred_at AT TIME ZONE 'Asia/Kolkata' < b.month_start + INTERVAL '1 month'
GROUP BY t.rail, t.response_code, r.short_description, r.category
ORDER BY failure_count DESC
LIMIT 10"""


@lru_cache(maxsize=1)
def build_chain():
    settings = get_settings()

    llm = ChatOpenAI(
        model=settings.openai_chat_model,
        temperature=0,
        api_key=settings.openai_api_key,
    )

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", SYSTEM_PROMPT),
            ("human", EXAMPLE_QUESTION_1),
            (
                "ai",
                "{{"
                '"answerable": true, '
                f'"sql": {EXAMPLE_SQL_1!r}, '
                '"reasoning": "Anchors the window to the latest month in the '
                'data and computes the failed share per rail.", '
                '"assumptions": ["Last month means the most recent calendar '
                'month present in the data, not the current wall-clock month."]'
                "}}",
            ),
            ("human", EXAMPLE_QUESTION_2),
            (
                "ai",
                "{{"
                '"answerable": true, '
                f'"sql": {EXAMPLE_SQL_2!r}, '
                '"reasoning": "Joins failures to the reference table on both '
                'rail and code to attach each code\'s meaning.", '
                '"assumptions": []'
                "}}",
            ),
            ("human", "{question}"),
        ]
    ).partial(schema_context=build_schema_context())

    return prompt | llm.with_structured_output(GeneratedSQL)


def generate_sql(question: str) -> GeneratedSQL:
    return build_chain().invoke({"question": question})
