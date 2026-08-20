"""Split extracted documents into retrievable chunks.

Three strategies, because the corpus holds two genres and one query type.

  Markdown runbooks split on headings, so each chunk is one self-contained
  explanation.

  Code tables split on line count, because a table row is a semantic unit
  and paragraph-oriented splitting would strand codes away from meanings.

  Code cards are focused single-code extracts, generated for every seeded
  code found in a table document. The dominant query against this corpus
  is "what does code X mean", and a window chunk holding a dozen codes
  answers that imprecisely. Cards also carry a clean (rail, response_code)
  tag, which is what lets the hybrid path join retrieved documentation to
  aggregated transaction data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

MANIFEST_PATH = Path("data/sources/manifest.yaml")
PROCESSED_DIR = Path("data/processed")

TABLE_LINES_PER_CHUNK = 12
TABLE_LINE_OVERLAP = 3
CODE_CARD_MAX_LINES = 4
PROSE_MAX_CHARS = 2200
MIN_CHUNK_CHARS = 60

# Chunks made mostly of very short lines are extraction debris rather than
# prose: flattened JSON, table gutters, stray punctuation. They embed to
# noise and pollute retrieval, so they are dropped at planning time.
DEGENERATE_SHORT_LINE_SHARE = 0.4
DEGENERATE_LINE_CHARS = 5

# A chunk listing this many code-like tokens at line starts is a table
# rather than an explanation of one code, so it gets no code tag.
MAX_CODE_TOKENS_FOR_TAG = 3

HEADING_RE = re.compile(r"^#{2,3}\s+")
CODE_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z0-9]{2,4})(?![A-Za-z0-9])")
LINE_START_CODE_RE = re.compile(r"^\s*([A-Z0-9]{2,4})(?![A-Za-z0-9])")


@dataclass
class Chunk:
    document_filename: str
    chunk_index: int
    content: str
    rail: str | None = None
    response_code: str | None = None
    is_code_card: bool = False


@dataclass
class DocumentPlan:
    entry: dict
    text: str
    chunks: list[Chunk] = field(default_factory=list)


def load_manifest_entries() -> list[dict]:
    return yaml.safe_load(MANIFEST_PATH.read_text()).get("documents") or []


def _split_markdown(text: str) -> list[str]:
    """One chunk per heading section, splitting any oversized section."""
    sections: list[str] = []
    current: list[str] = []

    for line in text.splitlines():
        if HEADING_RE.match(line) and current:
            sections.append("\n".join(current).strip())
            current = [line]
        else:
            current.append(line)
    if current:
        sections.append("\n".join(current).strip())

    output: list[str] = []
    for section in sections:
        if len(section) <= PROSE_MAX_CHARS:
            output.append(section)
            continue
        heading = section.splitlines()[0]
        buffer = ""
        for paragraph in section.split("\n\n"):
            if len(buffer) + len(paragraph) > PROSE_MAX_CHARS and buffer:
                output.append(buffer.strip())
                buffer = f"{heading}\n(continued)\n\n{paragraph}"
            else:
                buffer = f"{buffer}\n\n{paragraph}" if buffer else paragraph
        if buffer.strip():
            output.append(buffer.strip())

    return output


def _split_table(text: str) -> list[str]:
    """Fixed windows of lines with overlap, so a wrapped row is never lost."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    step = TABLE_LINES_PER_CHUNK - TABLE_LINE_OVERLAP

    chunks = []
    for start in range(0, len(lines), step):
        window = lines[start : start + TABLE_LINES_PER_CHUNK]
        if window:
            chunks.append("\n".join(window))
        if start + TABLE_LINES_PER_CHUNK >= len(lines):
            break
    return chunks


def _tag_code(
    content: str, rails: list[str], known: dict[str, set[str]]
) -> tuple[str | None, str | None]:
    """Tag a chunk only when it is plausibly about a single code.

    Two conditions. The chunk must mention exactly one seeded code, and it
    must not read as a code listing. Without the second condition a table
    holding fifteen codes gets tagged with whichever one happens to be
    seeded, producing a join key that points at a generic table dump.
    """
    line_start_codes = {
        match.group(1)
        for line in content.splitlines()
        if (match := LINE_START_CODE_RE.match(line))
    }
    if len(line_start_codes) > MAX_CODE_TOKENS_FOR_TAG:
        return (rails[0] if len(rails) == 1 else None), None

    found: set[tuple[str, str]] = set()
    tokens = set(CODE_TOKEN_RE.findall(content.upper()))
    for rail in rails:
        for token in tokens:
            if token in known.get(rail, set()):
                found.add((rail, token))

    if len(found) == 1:
        return found.pop()
    return (rails[0] if len(rails) == 1 else None), None


def _build_code_cards(
    text: str, rails: list[str], known: dict[str, set[str]]
) -> list[tuple[str, str, str]]:
    """One focused extract per seeded code found in a table document."""
    lines = text.splitlines()
    cards: list[tuple[str, str, str]] = []

    for rail in rails:
        for code in sorted(known.get(rail, set())):
            pattern = re.compile(rf"^\s*{re.escape(code)}(?![A-Za-z0-9])")
            for index, line in enumerate(lines):
                if not pattern.match(line):
                    continue
                # Stop at the next line beginning with a different code,
                # so the card describes one code rather than averaging its
                # embedding across several neighbours.
                window = [lines[index]]
                for following in lines[index + 1 : index + 1 + CODE_CARD_MAX_LINES]:
                    match = LINE_START_CODE_RE.match(following)
                    if match and match.group(1) != code:
                        break
                    window.append(following)
                body = "\n".join(ln.strip() for ln in window if ln.strip())
                content = f"{rail} response code {code}\n{body}"
                cards.append((content, rail, code))
                break

    return cards


def _is_degenerate(content: str) -> bool:
    """True when a chunk is extraction debris rather than readable text."""
    lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
    if len(lines) < 3:
        return False
    short = sum(1 for ln in lines if len(ln) < DEGENERATE_LINE_CHARS)
    return short / len(lines) > DEGENERATE_SHORT_LINE_SHARE


def build_plan(known_codes: dict[str, set[str]]) -> list[DocumentPlan]:
    plans: list[DocumentPlan] = []

    for entry in load_manifest_entries():
        path = PROCESSED_DIR / f"{Path(entry['filename']).stem}.txt"
        if not path.exists():
            continue

        text = path.read_text()
        rails = entry.get("rails") or []
        is_markdown = Path(entry["filename"]).suffix.lower() == ".md"

        pieces = _split_markdown(text) if is_markdown else _split_table(text)

        chunks: list[Chunk] = []
        index = 0
        for piece in pieces:
            if len(piece.strip()) < MIN_CHUNK_CHARS or _is_degenerate(piece):
                continue
            rail, code = _tag_code(piece, rails, known_codes)
            chunks.append(
                Chunk(
                    document_filename=entry["filename"],
                    chunk_index=index,
                    content=piece.strip(),
                    rail=rail,
                    response_code=code,
                )
            )
            index += 1

        # Runbooks already have a section per code, so cards would duplicate.
        if not is_markdown:
            for content, rail, code in _build_code_cards(text, rails, known_codes):
                chunks.append(
                    Chunk(
                        document_filename=entry["filename"],
                        chunk_index=index,
                        content=content,
                        rail=rail,
                        response_code=code,
                        is_code_card=True,
                    )
                )
                index += 1

        plans.append(DocumentPlan(entry=entry, text=text, chunks=chunks))

    return plans
