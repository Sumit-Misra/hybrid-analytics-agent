"""Grounded answer generation over retrieved documentation.

The grounded flag is the point of this chain. Retrieval always returns
something, so it cannot tell you a question is off-topic. Without an
explicit grounding signal, the model answers from its own knowledge of
payment schemes and the result looks identical to a sourced answer.

Citations are verified after generation rather than trusted: a model can
emit an index that was never provided.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from hybrid_agent.config import get_settings
from hybrid_agent.rag_path.retrieve import (
    DEFAULT_TOP_K,
    RetrievedChunk,
    format_context,
    retrieve,
)

# Appended to the caveat whenever a cited chunk is SYNTHETIC. A module
# constant so tests assert on the behaviour rather than on wording, and
# the two cannot drift apart.
SYNTHETIC_DISCLOSURE = (
    "Part of this answer draws on an operational runbook authored for this "
    "project, not a published scheme specification."
)


class GroundedAnswer(BaseModel):
    grounded: bool = Field(
        description=(
            "True only if the retrieved context actually contains the "
            "information needed. False when the context is unrelated to the "
            "question, or relates to the domain but does not answer it. "
            "Never set true because you happen to know the answer."
        )
    )
    answer: str = Field(
        default="",
        description=(
            "The answer, with every factual claim carrying a bracketed "
            "citation such as [1] or [2] referring to the numbered context "
            "blocks. Empty when grounded is false."
        ),
    )
    cited_sources: list[int] = Field(
        default_factory=list,
        description="Context block numbers cited in the answer.",
    )
    caveat: str = Field(
        default="",
        description=(
            "A limitation the reader should know: that a source is a "
            "synthetic runbook rather than a published specification, that "
            "a code means different things on different rails, or that the "
            "context only partly answers the question. Empty if none."
        ),
    )


SYSTEM_PROMPT = """\
You answer questions about payment scheme response codes using ONLY the \
numbered context blocks provided. You have background knowledge of payment \
systems; you must not use it. If the context does not contain the answer, \
say so.

GROUNDING
- Set grounded to false when the context does not answer the question, \
even if you know the answer independently. This is the correct outcome \
for off-topic questions and for questions about codes absent from the \
corpus.
- Never supplement the context with remembered facts. An answer that \
looks sourced but is not is worse than no answer.

CITATIONS
- Every factual claim carries a bracketed citation: [1], [2], and so on.
- Cite only block numbers that appear in the context. Never invent one.
- List every number you cited in cited_sources.

PROVENANCE
Each block is marked PUBLIC or SYNTHETIC. PUBLIC blocks come from \
published scheme, bank, or processor documentation. SYNTHETIC blocks are \
operational runbooks written for this project and carry no official \
standing. When your answer relies on a SYNTHETIC block, say so in the \
caveat. Never present a synthetic runbook as a scheme specification.

AMBIGUITY
Response codes are namespaced per rail: card 91 and IMPS 91 are unrelated. \
If the question names a code without a rail and the context covers more \
than one rail, explain both and note the ambiguity in the caveat.

STYLE
Answer in two to five sentences. Prefer the documentation's own \
terminology. Do not pad with generic advice.\
"""

PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", SYSTEM_PROMPT),
        (
            "human",
            "CONTEXT\n{context}\n\nQUESTION\n{question}",
        ),
    ]
)


@lru_cache(maxsize=1)
def build_chain():
    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.openai_chat_model,
        temperature=0,
        api_key=settings.openai_api_key,
    )
    return PROMPT | llm.with_structured_output(GroundedAnswer)


@dataclass
class RagResult:
    grounded: bool
    answer: str
    caveat: str
    chunks: list[RetrievedChunk]
    cited_sources: list[int]
    invalid_citations: list[int]
    used_synthetic: bool


def answer_question(question: str, top_k: int = DEFAULT_TOP_K) -> RagResult:
    chunks = retrieve(question, top_k=top_k)

    if not chunks:
        return RagResult(
            grounded=False,
            answer="",
            caveat="No documentation was retrieved for this question.",
            chunks=[],
            cited_sources=[],
            invalid_citations=[],
            used_synthetic=False,
        )

    generated = build_chain().invoke(
        {"context": format_context(chunks), "question": question}
    )

    valid_range = range(1, len(chunks) + 1)
    cited = [n for n in generated.cited_sources if n in valid_range]
    invalid = [n for n in generated.cited_sources if n not in valid_range]

    used_synthetic = any(
        chunks[n - 1].provenance == "SYNTHETIC" for n in cited
    )

    # The synthetic-source disclosure is enforced here rather than left to
    # the prompt. The model reliably sets the flag but often omits the
    # caveat, and this is the one label the project cannot ship without:
    # a runbook authored for this project must never read as a published
    # scheme specification.
    caveat = generated.caveat
    if used_synthetic and SYNTHETIC_DISCLOSURE not in caveat:
        caveat = (
            f"{caveat} {SYNTHETIC_DISCLOSURE}".strip()
            if caveat
            else SYNTHETIC_DISCLOSURE
        )

    return RagResult(
        grounded=generated.grounded,
        answer=generated.answer,
        caveat=caveat,
        chunks=chunks,
        cited_sources=cited,
        invalid_citations=invalid,
        used_synthetic=used_synthetic,
    )
