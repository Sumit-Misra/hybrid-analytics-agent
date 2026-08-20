"""Download the corpus described in data/sources/manifest.yaml.

Documents are not committed. This script plus the manifest reconstruct
them, and checksums are recorded so silent upstream changes are visible.
"""

import hashlib
import json
import sys
from pathlib import Path

import httpx
import yaml

MANIFEST_PATH = Path("data/sources/manifest.yaml")
CHECKSUM_PATH = Path("data/sources/checksums.json")
RAW_DIR = Path("data/raw")

# Some regulator and bank sites reject requests without a browser-like
# user agent.
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    )
}


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    manifest = yaml.safe_load(MANIFEST_PATH.read_text())
    documents = manifest.get("documents") or []
    if not documents:
        sys.exit("manifest lists no documents")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    known = json.loads(CHECKSUM_PATH.read_text()) if CHECKSUM_PATH.exists() else {}

    succeeded, failed = [], []

    with httpx.Client(
        headers=HEADERS, follow_redirects=True, timeout=60.0
    ) as client:
        for entry in documents:
            if entry.get("provenance") == "SYNTHETIC":
                continue

            filename = entry["filename"]
            target = RAW_DIR / filename

            if target.exists():
                print(f"skip     {filename} (already present)")
                succeeded.append(filename)
                continue

            try:
                response = client.get(entry["source_url"])
                response.raise_for_status()
            except Exception as error:  # noqa: BLE001 - report and continue
                print(f"FAILED   {filename}: {type(error).__name__}: {error}")
                failed.append((filename, entry["source_url"]))
                continue

            target.write_bytes(response.content)
            print(f"fetched  {filename} ({len(response.content):,} bytes)")
            succeeded.append(filename)

    print()
    for filename in succeeded:
        path = RAW_DIR / filename
        if not path.exists():
            continue
        digest = sha256_of(path)
        previous = known.get(filename)
        if previous and previous != digest:
            print(f"CHANGED  {filename}: upstream content differs from recorded hash")
        known[filename] = digest

    CHECKSUM_PATH.write_text(json.dumps(known, indent=2, sort_keys=True) + "\n")

    print(f"\n{len(succeeded)} present, {len(failed)} failed")
    if failed:
        print("\nDownload these by hand into data/raw/ using the exact filename:")
        for filename, url in failed:
            print(f"  {filename}\n    {url}")


if __name__ == "__main__":
    main()
