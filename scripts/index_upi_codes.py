"""Parse code-to-description pairs out of the extracted UPI reference.

Descriptions wrap across lines in the source PDF, so entries accumulate
until the next line that starts with a code token.
"""

import json
import re
from pathlib import Path

SOURCE = Path("data/processed/upi_response_codes_axis.txt")
TARGET = Path("data/processed/upi_code_index.json")

CODE_START = re.compile(r"^([A-Z0-9]{2,4})(?![A-Za-z0-9])\s*(.*)$")
STATUS_TAIL = re.compile(
    r"\s*(REJECTED|PROCESSED|DEEMED|PENDING)\b.*$", re.I
)

SEEDED = [
    "00", "B3", "U16", "U28", "U30", "U54", "U69",
    "X6", "XH", "Z9", "ZA", "ZI", "ZM",
]
KEYWORDS = ("timeout", "time out", "timed out", "expire", "late response",
            "no response", "deemed", "pending")


def main() -> None:
    entries: dict[str, str] = {}
    current_code, buffer = None, []

    for line in SOURCE.read_text().splitlines():
        match = CODE_START.match(line.strip())
        if match:
            if current_code and current_code not in entries:
                entries[current_code] = " ".join(buffer).strip()
            current_code = match.group(1)
            buffer = [match.group(2)]
        elif current_code:
            buffer.append(line.strip())

    if current_code and current_code not in entries:
        entries[current_code] = " ".join(buffer).strip()

    cleaned = {}
    for code, description in entries.items():
        description = STATUS_TAIL.sub("", description)
        description = re.sub(r"\s{2,}", " ", description).strip()
        if description:
            cleaned[code] = description

    TARGET.write_text(json.dumps(cleaned, indent=2, sort_keys=True) + "\n")
    print(f"indexed {len(cleaned)} codes -> {TARGET}\n")

    print("=== codes currently seeded ===")
    for code in SEEDED:
        print(f"  {code:5} {cleaned.get(code, '(not found)')[:80]}")

    print("\n=== timeout / expiry / deemed candidates ===")
    for code, description in sorted(cleaned.items()):
        if any(k in description.lower() for k in KEYWORDS):
            print(f"  {code:5} {description[:80]}")


if __name__ == "__main__":
    main()
