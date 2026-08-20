"""Report which seeded response codes are genuinely documented.

A code only counts as covered when it appears in a document that declares
its rail in the manifest, on a line that also carries descriptive text.
Bare substring matching massively overstates coverage: UPI, IMPS and card
schemes reuse the same code spellings for unrelated meanings.
"""

import re
from pathlib import Path

import yaml
from sqlalchemy import text

from hybrid_agent.db import get_engine

PROCESSED_DIR = Path("data/processed")
MANIFEST_PATH = Path("data/sources/manifest.yaml")

# A line holding a code plus at least this many words is plausibly a
# definition rather than a stray table cell.
MIN_DESCRIPTIVE_WORDS = 3

WORD_RE = re.compile(r"[A-Za-z]{3,}")


def load_documents() -> list[dict]:
    """Extracted text keyed with the rails each document actually covers."""
    manifest = yaml.safe_load(MANIFEST_PATH.read_text())
    documents = []
    for entry in manifest.get("documents") or []:
        path = PROCESSED_DIR / f"{Path(entry['filename']).stem}.txt"
        if not path.exists():
            continue
        documents.append(
            {
                "name": path.stem,
                "rails": set(entry.get("rails") or []),
                "lines": path.read_text().splitlines(),
            }
        )
    return documents


def find_definition(documents: list[dict], rail: str, code: str) -> tuple[str, str]:
    """Return (document name, matching line), or ('', '') if undocumented."""
    pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(code)}(?![A-Za-z0-9])")

    for doc in documents:
        if rail not in doc["rails"]:
            continue
        for line in doc["lines"]:
            if not pattern.search(line):
                continue
            remainder = pattern.sub(" ", line)
            if len(WORD_RE.findall(remainder)) >= MIN_DESCRIPTIVE_WORDS:
                return doc["name"], line.strip()
    return "", ""


def main() -> None:
    documents = load_documents()
    if not documents:
        raise SystemExit("no extracted text; run scripts/extract_documents.py first")

    print("documents and the rails they claim:")
    for doc in documents:
        rails = ", ".join(sorted(doc["rails"])) or "(none declared)"
        print(f"  {doc['name']:42} {rails}")
    print()

    with get_engine().connect() as conn:
        codes = conn.execute(
            text("SELECT rail, code FROM response_codes ORDER BY rail, code")
        ).all()

    missing: dict[str, list[str]] = {}
    covered = 0

    for rail, code in codes:
        source, line = find_definition(documents, rail, code)
        if source:
            covered += 1
            print(f"OK   {rail:5} {code:5} {line[:88]}")
        else:
            missing.setdefault(rail, []).append(code)

    print("\n" + "-" * 96)
    print(f"{covered}/{len(codes)} codes are documented in a rail-matched source")

    if missing:
        print("\nUndocumented, needs a synthetic runbook:")
        for rail, rail_codes in sorted(missing.items()):
            print(f"  {rail:6} ({len(rail_codes):2}) {', '.join(rail_codes)}")


if __name__ == "__main__":
    main()
