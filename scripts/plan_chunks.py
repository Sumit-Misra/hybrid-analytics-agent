"""Preview chunking and estimate embedding cost. Spends nothing."""

from collections import Counter

from sqlalchemy import text

from hybrid_agent.config import get_settings
from hybrid_agent.db import get_engine
from hybrid_agent.ingestion.chunk import build_plan

# Published rate for text-embedding-3-small, USD per million tokens.
USD_PER_MILLION_TOKENS = 0.02
CHARS_PER_TOKEN = 4.0


def load_known_codes() -> dict[str, set[str]]:
    with get_engine().connect() as conn:
        rows = conn.execute(text("SELECT rail, code FROM response_codes")).all()
    known: dict[str, set[str]] = {}
    for rail, code in rows:
        known.setdefault(rail, set()).add(code.upper())
    return known


def main() -> None:
    settings = get_settings()
    plans = build_plan(load_known_codes())

    total_chunks = 0
    total_chars = 0
    tagged = 0

    print(f"{'document':42} {'chunks':>7} {'tagged':>7} {'avg chars':>10}")
    print("-" * 70)

    for plan in plans:
        chunks = plan.chunks
        if not chunks:
            continue
        chars = sum(len(c.content) for c in chunks)
        tagged_here = sum(1 for c in chunks if c.response_code)
        total_chunks += len(chunks)
        total_chars += chars
        tagged += tagged_here
        name = plan.entry["filename"][:40]
        print(f"{name:42} {len(chunks):7} {tagged_here:7} {chars // len(chunks):10}")

    tokens = total_chars / CHARS_PER_TOKEN
    cost = tokens / 1_000_000 * USD_PER_MILLION_TOKENS

    print("-" * 70)
    print(f"{'TOTAL':42} {total_chunks:7} {tagged:7}")
    print(f"\nmodel            : {settings.openai_embedding_model}")
    print(f"characters       : {total_chars:,}")
    print(f"estimated tokens : {tokens:,.0f}")
    print(f"estimated cost   : USD {cost:.4f}")

    codes = Counter(
        f"{c.rail}/{c.response_code}"
        for plan in plans
        for c in plan.chunks
        if c.response_code
    )
    print(f"\ndistinct codes tagged: {len(codes)}")

    print("\n=== sample: first runbook chunk ===")
    for plan in plans:
        if plan.entry.get("provenance") == "SYNTHETIC" and plan.chunks:
            chunk = plan.chunks[1] if len(plan.chunks) > 1 else plan.chunks[0]
            print(f"[{chunk.rail}/{chunk.response_code}] {chunk.content[:500]}")
            break

    cards = [c for plan in plans for c in plan.chunks if c.is_code_card]
    print(f"\ncode cards generated : {len(cards)}")

    print("\n=== sample: code cards for the planted incidents ===")
    for want in (("UPI", "U30"), ("CARD", "91")):
        for card in cards:
            if (card.rail, card.response_code) == want:
                print(f"\n[{card.rail}/{card.response_code}]\n{card.content[:400]}")
                break
        else:
            print(f"\n[{want[0]}/{want[1]}] NO CARD GENERATED")

    print("\n=== sample: first table chunk ===")
    for plan in plans:
        if plan.entry.get("provenance") == "PUBLIC" and plan.chunks:
            chunk = plan.chunks[0]
            print(f"[{chunk.rail}/{chunk.response_code}] {chunk.content[:500]}")
            break


if __name__ == "__main__":
    main()
