"""End-to-end RAG: retrieve, generate, verify citations."""

from hybrid_agent.rag_path.answer import answer_question

QUESTIONS = [
    "What does UPI response code U30 mean?",
    "What does response code 91 mean?",
    "What should I do when IMPS returns 91?",
    "How do I triage NEFT batch cutoff failures?",
    "What is the capital of France?",
    "What does UPI response code ZZ99 mean?",
]


def main() -> None:
    for question in QUESTIONS:
        result = answer_question(question)
        print("=" * 78)
        print(f"Q: {question}")
        print(f"grounded: {result.grounded}   synthetic source: {result.used_synthetic}")

        if result.grounded:
            print(f"\n{result.answer}\n")
            if result.caveat:
                print(f"caveat: {result.caveat}")
            for n in result.cited_sources:
                chunk = result.chunks[n - 1]
                print(
                    f"  [{n}] {chunk.source_name} ({chunk.provenance}) "
                    f"{str(chunk.rail)}/{str(chunk.response_code)}"
                )
        else:
            print(f"REFUSED: {result.caveat or 'context did not answer the question'}")

        if result.invalid_citations:
            print(f"  INVALID CITATIONS: {result.invalid_citations}")
        print()


if __name__ == "__main__":
    main()
