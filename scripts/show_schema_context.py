"""Print the schema grounding block sent to the model."""

from hybrid_agent.sql_path.schema import build_schema_context

if __name__ == "__main__":
    context = build_schema_context()
    print(context)
    print(f"\n--- {len(context):,} chars, roughly {len(context) // 4:,} tokens ---")
