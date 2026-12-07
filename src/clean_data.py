"""Phase 1: Load and clean all sheets from movie_buddy_starter_3000.xlsx."""

import json
from pathlib import Path
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WORKBOOK_PATHS = [
    ROOT / "dataset" / "movie_buddy_starter_3000.xlsx",
    ROOT / "data" / "movie_buddy_starter_3000.xlsx",
]
PROCESSED_DIR = ROOT / "data" / "processed"


def resolve_workbook_path(workbook_path: Path | None = None) -> Path:
    """Return the first existing workbook path."""
    if workbook_path is not None:
        if workbook_path.is_file():
            return workbook_path
        raise FileNotFoundError(f"Workbook not found: {workbook_path}")
    for candidate in DEFAULT_WORKBOOK_PATHS:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "Could not find movie_buddy_starter_3000.xlsx in dataset/ or data/."
    )


def _clean_str_series(series: pd.Series, default: str = "") -> pd.Series:
    return (
        series.fillna(default)
        .astype(str)
        .str.strip()
        .replace({"": default, "nan": default, "None": default, "NaN": default})
    )


def _clean_bool_series(series: pd.Series) -> pd.Series:
    return series.map(
        lambda v: bool(v)
        if isinstance(v, bool)
        else str(v).strip().lower() in {"true", "1", "yes"}
    )


def clean_titles(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the Titles sheet according to the Data dictionary."""
    df = df.dropna(how="all").copy()

    # Empty certification_in must always become 'Unknown' (never safe or unsafe)
    df["certification_in"] = _clean_str_series(df["certification_in"], default="Unknown")

    int_cols = ["release_year", "runtime_min", "seasons", "episodes", "vote_count"]
    for col in int_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")

    float_cols = ["binge_hours", "rating", "popularity"]
    for col in float_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")

    for col in ["free_to_watch", "has_plot"]:
        df[col] = _clean_bool_series(df[col])

    str_cols = [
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
        "watch_page_url",
        "poster_url",
        "tmdb_url",
        "imdb_url",
        "search_text",
        "data_as_of",
    ]
    for col in str_cols:
        if col in df.columns:
            df[col] = _clean_str_series(df[col], default="")

    return df


def clean_where_to_watch(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the Where to watch sheet and keep India region rows."""
    df = df.dropna(how="all").copy()
    for col in ["title_id", "title", "platform", "platform_group", "access_type", "region", "as_of"]:
        if col in df.columns:
            df[col] = _clean_str_series(df[col], default="")

    df = df[df["region"].str.upper() == "IN"].copy()
    df = df.drop_duplicates(
        subset=["title_id", "platform", "platform_group", "access_type", "region", "as_of"]
    )
    return df


def build_where_to_watch_lookup(
    titles_df: pd.DataFrame, wtw_df: pd.DataFrame
) -> dict[str, list[dict[str, str]]]:
    """Build a lookup keyed by title_id with platform_group, access_type, and as_of."""
    lookup: dict[str, list[dict[str, str]]] = {
        tid: [] for tid in titles_df["title_id"].tolist()
    }
    for row in wtw_df.itertuples(index=False):
        tid = row.title_id
        if tid in lookup:
            lookup[tid].append(
                {
                    "platform_group": row.platform_group,
                    "platform": row.platform,
                    "access_type": row.access_type,
                    "region": row.region,
                    "as_of": row.as_of,
                }
            )
    return lookup


def run_phase1(workbook_path: Path | None = None, output_dir: Path = PROCESSED_DIR) -> dict:
    """Load all 4 sheets, clean them, and persist outputs to data/processed/."""
    wb_path = resolve_workbook_path(workbook_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    sheets = pd.read_excel(wb_path, sheet_name=None, engine="openpyxl")

    titles_df = clean_titles(sheets["Titles"])
    wtw_df = clean_where_to_watch(sheets["Where to watch"])
    dict_df = sheets["Data dictionary"].dropna(how="all").copy()
    sources_df = sheets["Sources and credits"].dropna(how="all").copy()

    for col in dict_df.columns:
        dict_df[col] = _clean_str_series(dict_df[col], default="")
    for col in sources_df.columns:
        sources_df[col] = _clean_str_series(sources_df[col], default="")

    wtw_lookup = build_where_to_watch_lookup(titles_df, wtw_df)

    # Attach clean platform_groups summary column to Titles for downstream filtering
    titles_df["platform_groups"] = titles_df["title_id"].map(
        lambda tid: ", ".join(
            sorted({entry["platform_group"] for entry in wtw_lookup.get(tid, []) if entry["platform_group"]})
        )
    )

    titles_df.to_csv(output_dir / "titles_cleaned.csv", index=False)
    wtw_df.to_csv(output_dir / "where_to_watch_cleaned.csv", index=False)
    dict_df.to_csv(output_dir / "data_dictionary.csv", index=False)
    sources_df.to_csv(output_dir / "sources_and_credits.csv", index=False)

    with open(output_dir / "where_to_watch_lookup.json", "w", encoding="utf-8") as f:
        json.dump(wtw_lookup, f, indent=2, ensure_ascii=False)

    return {
        "titles": titles_df,
        "where_to_watch": wtw_df,
        "data_dictionary": dict_df,
        "sources_and_credits": sources_df,
        "where_to_watch_lookup": wtw_lookup,
    }


if __name__ == "__main__":
    result = run_phase1()
    print("=== Phase 1 Row Counts ===")
    for name in ("titles", "where_to_watch", "data_dictionary", "sources_and_credits"):
        print(f"{name}: {len(result[name])} rows")

    print("\n=== Sample Titles (5 rows) ===")
    cols = [
        "title_id",
        "type",
        "title",
        "language",
        "release_year",
        "certification_in",
        "free_to_watch",
        "platform_groups",
    ]
    print(result["titles"][cols].head(5).to_string(index=False))

    print("\n=== Sample Where to Watch (5 rows) ===")
    print(result["where_to_watch"].head(5).to_string(index=False))
