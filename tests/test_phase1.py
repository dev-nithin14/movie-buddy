"""Phase 1 unit tests: data loading, cleaning, and data/processed outputs."""

import json
from pathlib import Path
import pandas as pd
from src.clean_data import PROCESSED_DIR, run_phase1


def test_phase1_outputs_and_cleaning():
    result = run_phase1()

    titles_df = result["titles"]
    wtw_df = result["where_to_watch"]
    dict_df = result["data_dictionary"]
    sources_df = result["sources_and_credits"]
    lookup = result["where_to_watch_lookup"]

    assert len(titles_df) == 3000
    assert len(wtw_df) == 8886
    assert len(dict_df) > 0
    assert len(sources_df) > 0
    assert len(lookup) == 3000

    # Empty certification_in must be normalized to 'Unknown'
    assert titles_df["certification_in"].isna().sum() == 0
    assert (titles_df["certification_in"].str.strip() == "").sum() == 0
    assert (titles_df["certification_in"] == "Unknown").sum() == 1226

    # All region rows in Where to watch are IN
    assert (wtw_df["region"] == "IN").all()

    # Check processed files exist on disk
    for filename in (
        "titles_cleaned.csv",
        "where_to_watch_cleaned.csv",
        "data_dictionary.csv",
        "sources_and_credits.csv",
        "where_to_watch_lookup.json",
    ):
        assert (PROCESSED_DIR / filename).is_file()

    # Verify JSON lookup round-trip
    saved_lookup = json.loads((PROCESSED_DIR / "where_to_watch_lookup.json").read_text(encoding="utf-8"))
    assert len(saved_lookup) == 3000
    assert isinstance(pd.read_csv(PROCESSED_DIR / "titles_cleaned.csv"), pd.DataFrame)
