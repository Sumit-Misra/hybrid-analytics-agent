"""Extract normalised plain text from the raw corpus.

Extraction is deliberately separate from chunking and embedding so the
text can be inspected before any paid API call. Bad extraction embeds
without complaint and fails silently at retrieval time.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import yaml
from bs4 import BeautifulSoup
from pypdf import PdfReader

MANIFEST_PATH = Path("data/sources/manifest.yaml")
RAW_DIR = Path("data/raw")
SYNTHETIC_DIR = Path("data/synthetic")
PROCESSED_DIR = Path("data/processed")

# HTML elements that are page furniture rather than content.
HTML_NOISE_TAGS = (
    "script", "style", "nav", "header", "footer", "aside",
    "noscript", "form", "button", "svg",
)

# A short line repeated across most pages is a running header or footer.
BOILERPLATE_PAGE_SHARE = 0.5
BOILERPLATE_MAX_LENGTH = 80

PAGE_NUMBER_RE = re.compile(r"^\s*(page\s*)?\d+(\s*(of|/)\s*\d+)?\s*$", re.I)


def load_manifest() -> list[dict]:
    manifest = yaml.safe_load(MANIFEST_PATH.read_text())
    return manifest.get("documents") or []


def _strip_boilerplate(pages: list[str]) -> list[str]:
    """Remove running headers and footers detected by frequency."""
    if len(pages) < 4:
        return pages

    counts: Counter[str] = Counter()
    for page in pages:
        for line in {ln.strip() for ln in page.splitlines() if ln.strip()}:
            if len(line) <= BOILERPLATE_MAX_LENGTH:
                counts[line] += 1

    threshold = len(pages) * BOILERPLATE_PAGE_SHARE
    boilerplate = {line for line, count in counts.items() if count >= threshold}

    cleaned = []
    for page in pages:
        kept = [
            line
            for line in page.splitlines()
            if line.strip() not in boilerplate
            and not PAGE_NUMBER_RE.match(line)
        ]
        cleaned.append("\n".join(kept))
    return cleaned


def normalise(text: str) -> str:
    """Collapse runaway whitespace without destroying line structure.

    Line breaks are preserved because in a code table each row is a line,
    and joining them into a paragraph would destroy the code-to-meaning
    association the RAG path depends on.
    """
    text = text.replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]{2,}", "  ", text)
    lines = [line.rstrip() for line in text.split("\n")]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_pdf(path: Path) -> str:
    reader = PdfReader(path)
    pages = [page.extract_text() or "" for page in reader.pages]
    return normalise("\n\n".join(_strip_boilerplate(pages)))


def extract_html(path: Path) -> str:
    soup = BeautifulSoup(path.read_text(errors="ignore"), "html.parser")
    for tag in soup(list(HTML_NOISE_TAGS)):
        tag.decompose()

    # Tables carry the code lists, so render rows explicitly rather than
    # letting get_text run the cells together.
    parts: list[str] = []
    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in row.find_all(["th", "td"])]
            if any(cells):
                parts.append(" | ".join(cells))
        table.decompose()

    body = soup.get_text("\n", strip=True)
    return normalise(body + "\n\n" + "\n".join(parts))


def extract_document(entry: dict) -> tuple[Path, str] | None:
    """Fetched documents live in data/raw; authored ones in data/synthetic."""
    source = RAW_DIR / entry["filename"]
    if not source.exists():
        source = SYNTHETIC_DIR / entry["filename"]
    if not source.exists():
        return None

    if source.suffix.lower() == ".pdf":
        text = extract_pdf(source)
    elif source.suffix.lower() in {".html", ".htm"}:
        text = extract_html(source)
    else:
        text = normalise(source.read_text(errors="ignore"))

    target = PROCESSED_DIR / f"{source.stem}.txt"
    return target, text


def extract_all() -> list[tuple[str, int]]:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    results: list[tuple[str, int]] = []

    for entry in load_manifest():
        extracted = extract_document(entry)
        if extracted is None:
            print(f"missing  {entry['filename']} (not in data/raw)")
            continue
        target, text = extracted
        target.write_text(text)
        results.append((target.name, len(text)))

    return results
