"""Inspect retrieval without generating an answer."""

from hybrid_agent.rag_path.retrieve import extract_codes, extract_rail, retrieve

QUESTIONS = [
    "What does UPI response code U30 mean?",
    "What does response code 91 mean?",
    "What should I do when IMPS returns 91?",
    "Why did the UPI debit fail at the remitter bank?",
    "How do I triage NEFT batch cutoff failures?",
    "What is the capital of France?",
]


def main() -> None:
    for question in QUESTIONS:
        rail = extract_rail(question)
        codes = extract_codes(question, rail)
        print("=" * 78)
        print(f"Q: {question}")
        print(f"rail: {rail}   codes: {codes}")
        print("-" * 78)

        for index, chunk in enumerate(retrieve(question), start=1):
            distance = "exact" if chunk.distance is None else f"{chunk.distance:.4f}"
            snippet = chunk.content.replace("\n", " / ")[:62]
            print(
                f"  {index}. [{chunk.provenance[:4]}] {str(chunk.rail):5} "
                f"{str(chunk.response_code):5} {chunk.retrieved_by:12} "
                f"{distance:8} {snippet}"
            )
        print()


if __name__ == "__main__":
    main()
