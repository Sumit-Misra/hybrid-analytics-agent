"""Intent classification for the router.

The classifier decides; the paths correct it. Classification errors are
silent, so this node is deliberately not the only signal: the SQL path
reports answerable and the RAG path reports grounded, and the graph
reroutes on either. Two independent signals, one primary and one
corrective.

Low confidence is promoted to HYBRID rather than trusted. When the model
cannot separate two paths, running both and reconciling is more likely to
be right than committing to one at marginal confidence.

Note on CONFIDENCE_FLOOR: across an initial 13-question probe it never
fired, so it is an untested safety net rather than a demonstrated feature.
Raising it to catch the 0.80 band would also widen clean single-path
questions, which is the wrong trade. The golden set in Session 8 is what
should calibrate this value; the current number is a judgement call.
"""

from __future__ import annotations

from functools import lru_cache

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from hybrid_agent.config import get_settings
from hybrid_agent.graph.state import AgentState, DecisionStep, Route

# Below this, a SQL or RAG classification is widened to HYBRID. Set by
# judgement, not measurement: Session 8's golden set is what should
# calibrate it.
CONFIDENCE_FLOOR = 0.7


class Classification(BaseModel):
    route: Route = Field(
        description=(
            "SQL for questions answerable by counting, aggregating or "
            "comparing transaction records. RAG for questions about what "
            "something means or why it happens. HYBRID when the question "
            "has both a quantitative and an explanatory part. UNSUPPORTED "
            "when the question is not about payments data or documentation "
            "at all."
        )
    )
    confidence: float = Field(
        description=(
            "0.0 to 1.0. Report genuine uncertainty rather than defaulting "
            "high: a low score widens the route rather than failing."
        )
    )
    reasoning: str = Field(
        description="One sentence explaining the choice."
    )
    sql_focus: str = Field(
        default="",
        description=(
            "HYBRID only. The quantitative part of the question, rewritten "
            "as a standalone question with no explanatory clause. The SQL "
            "path refuses questions that ask what something means, so it "
            "must not be handed the explanatory half."
        ),
    )
    rag_focus: str = Field(
        default="",
        description=(
            "HYBRID only. The explanatory part, rewritten as a standalone "
            "question with no quantitative clause. Where the subject "
            "depends on the query result, phrase it generally."
        ),
    )


SYSTEM_PROMPT = """\
You route questions about a payments analytics system to one of three \
paths, or reject them.

THE SYSTEM HOLDS
- A transactions table: timestamp, rail (UPI, CARD, IMPS, NEFT, RTGS), \
amount, status, response code, merchant category. Roughly 250,000 rows \
covering August 2025 to July 2026.
- Payment scheme documentation: response code references and operational \
runbooks explaining what codes mean and how to handle them.

ROUTES
SQL - the answer is a number, a count, a rate, a ranking, or a trend from \
transaction records.
  "What was the UPI failure rate last quarter?"
  "Which merchant category fails most often?"

RAG - the answer is an explanation, definition, or procedure from \
documentation.
  "What does response code 91 mean?"
  "How should I handle an IMPS beneficiary bank outage?"

HYBRID - the question has BOTH a quantitative part and an explanatory \
part, and a complete answer needs both.
  "Which failure code spiked most last month and what causes it?"
  "Our UPI failures are up. What is driving that and what does the code mean?"

UNSUPPORTED - the question is about a SUBJECT this system does not \
cover. Judge the topic, never the phrasing.
  "What is the capital of France?"
  "Write me a poem."
  "What is our marketing budget?"

UNSUPPORTED is not for vague questions. A broad or underspecified question \
about payments is still a payments question, and the paths below can act \
on it. Route it, do not reject it.
  "Tell me about UPI failures." -> HYBRID
  "How are payments doing?" -> HYBRID
  "Anything wrong with cards lately?" -> HYBRID
Only reject when no amount of transaction data or scheme documentation \
could answer the question.

HANDLING VAGUE QUESTIONS
A vague but on-topic question goes to HYBRID. It is broad, so both a \
figure and an explanation are likely to be wanted, and running both paths \
is the safe response to not knowing which the user meant.

CHOOSING BETWEEN SQL AND HYBRID
This is the hard boundary. Prefer HYBRID when the question asks "why", \
"what causes", "what does that mean", or asks for an interpretation of a \
number rather than the number alone. A question answered with numbers \
that leaves the user asking "but what does that mean?" should have been \
HYBRID.

Prefer SQL when the question asks only for a figure, and a definition \
would add nothing.

DECOMPOSING A HYBRID QUESTION
When you choose HYBRID you must also split the question, because each \
path refuses the other's half. The SQL path rejects anything asking what \
something means; the documentation path rejects anything asking for a \
count or a rate. Handing both paths the whole question makes both refuse.

  "Which failure code spiked most last month and what causes it?"
    sql_focus: "Which failure code increased the most last month compared \
with the previous month?"
    rag_focus: "What causes payment failure response codes that indicate \
a debit failure at the remitter bank?"

  "UPI failures are up this month. What is driving it?"
    sql_focus: "What were the most common UPI failure codes last month \
compared with the previous month?"
    rag_focus: "What do the most common UPI failure codes mean?"

Where the explanatory half depends on a figure you do not have yet, \
phrase rag_focus generally rather than naming a specific code.

CONFIDENCE
Report real uncertainty. A confidence below 0.7 causes the question to be \
widened to HYBRID automatically, which is a safe outcome. Do not inflate \
confidence to seem decisive.\
"""

PROMPT = ChatPromptTemplate.from_messages(
    [("system", SYSTEM_PROMPT), ("human", "{question}")]
)


@lru_cache(maxsize=1)
def build_classifier():
    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.openai_chat_model,
        temperature=0,
        api_key=settings.openai_api_key,
    )
    return PROMPT | llm.with_structured_output(Classification)


def classify_node(state: AgentState) -> dict:
    result = build_classifier().invoke({"question": state["question"]})

    route = result.route
    detail = f"classified as {route} at confidence {result.confidence:.2f}"

    # Widen rather than guess. UNSUPPORTED is never widened: a low-
    # confidence rejection should still be checked by a real path.
    if result.confidence < CONFIDENCE_FLOOR and route in (Route.SQL, Route.RAG):
        detail += f", widened to HYBRID (below {CONFIDENCE_FLOOR})"
        route = Route.HYBRID
    elif result.confidence < CONFIDENCE_FLOOR and route is Route.UNSUPPORTED:
        detail += ", low confidence rejection widened to HYBRID"
        route = Route.HYBRID

    return {
        "route": route,
        "sql_focus": result.sql_focus,
        "rag_focus": result.rag_focus,
        "classification_reasoning": result.reasoning,
        "classification_confidence": result.confidence,
        "recovery_count": state.get("recovery_count", 0),
        "trail": [
            DecisionStep(
                node="classify",
                detail=detail,
                data={
                    "route": str(route),
                    "confidence": result.confidence,
                    "reasoning": result.reasoning,
                },
            )
        ],
    }
