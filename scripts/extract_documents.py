"""Extract normalised text from data/raw into data/processed."""

from hybrid_agent.ingestion.extract import extract_all

if __name__ == "__main__":
    for name, size in extract_all():
        print(f"extracted {name:45} {size:9,} chars")
