"""Phase 2: Entity-level chunking (1 Title = 1 Chunk) from data/processed/titles_cleaned.csv."""

import json
from pathlib import Path
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT / "data" / "processed"
CHUNKS_PATH = PROCESSED_DIR / "chunks.jsonl"

STR_FIELDS = [
    "title_id",
    "type",
    "title",
    "original_title",
    "language",
    "industry",
    "origin_country",
    "era",
    "length_bucket",
    "status",
    "certification_in",
    "genres",
    "keywords",
    "mood",
    "themes",
    "intensity",
    "watch_with",
    "content_notes",
    "hook",
    "overview",
    "director_or_creator",
    "top_cast",
    "streaming_in",
    "platform_groups",
    "watch_page_url",
    "poster_url",
    "tmdb_url",
    "imdb_url",
    "data_as_of",
]

INT_FIELDS = ["release_year", "runtime_min", "seasons", "episodes", "vote_count"]
FLOAT_FIELDS = ["binge_hours", "rating", "popularity"]
BOOL_FIELDS = ["free_to_watch", "has_plot"]


def build_chunk(row: pd.Series) -> dict:
    """Build one ChromaDB-ready chunk dict from a cleaned Titles row."""
    title_id = str(row["title_id"]).strip()
    document = str(row["search_text"]).strip()

    metadata: dict[str, str | int | float | bool] = {}

    for col in STR_FIELDS:
        val = row.get(col, "")
        metadata[col] = "" if pd.isna(val) else str(val).strip()

    if not metadata["certification_in"]:
        metadata["certification_in"] = "Unknown"

    for col in INT_FIELDS:
        val = row.get(col)
        if pd.notna(val):
            metadata[col] = int(val)

    for col in FLOAT_FIELDS:
        val = row.get(col)
        if pd.notna(val):
            metadata[col] = float(val)

    for col in BOOL_FIELDS:
        val = row.get(col)
        metadata[col] = bool(val) if pd.notna(val) else False

    return {
        "id": title_id,
        "document": document,
        "metadata": metadata,
    }


def run_phase2(
    input_csv: Path = PROCESSED_DIR / "titles_cleaned.csv",
    output_jsonl: Path = CHUNKS_PATH,
) -> list[dict]:
    """Generate 3,000 entity-level chunks and save to data/processed/chunks.jsonl."""
    df = pd.read_csv(input_csv)
    output_jsonl.parent.mkdir(parents=True, exist_ok=True)

    chunks: list[dict] = []
    with open(output_jsonl, "w", encoding="utf-8") as f:
        for _, row in df.iterrows():
            chunk = build_chunk(row)
            if not chunk["id"] or not chunk["document"]:
                raise ValueError(f"Invalid chunk for row: {row.get('title_id')}")
            chunks.append(chunk)
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    return chunks


if __name__ == "__main__":
    generated = run_phase2()
    print(f"Saved {len(generated)} chunks to {CHUNKS_PATH}")
    movie_sample = next(c for c in generated if c["metadata"]["type"] == "Movie")
    series_sample = next(c for c in generated if c["metadata"]["type"] == "Series")
    print("\n=== Sample Chunk 1 (Movie) ===")
    print(json.dumps(movie_sample, indent=2, ensure_ascii=False))
    print("\n=== Sample Chunk 2 (Series) ===")
    print(json.dumps(series_sample, indent=2, ensure_ascii=False))
