"""Phase 4 unit tests: hybrid retrieval, metadata filters, and zero-match handling."""

from src.retrieve import retrieve


def test_multi_filter_query_returns_grounded_results():
    out = retrieve(
        "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch",
        top_k=5,
    )
    assert out["status"] == "ok"
    assert 1 <= len(out["results"]) <= 5
    for item in out["results"]:
        m = item["metadata"]
        assert m["language"] in {"Kannada", "Hindi"}
        assert m["free_to_watch"] is True
        assert m["runtime_min"] <= 120


def test_more_like_excludes_seed_title():
    out = retrieve("more like Iron Man", top_k=5)
    assert out["status"] == "ok"
    titles = [item["metadata"]["title"] for item in out["results"]]
    assert "Iron Man" not in titles


def test_zero_match_returns_relax_suggestions():
    out = retrieve("1990s Kannada sci-fi series under 30 min free on Apple TV", top_k=5)
    assert out["status"] == "no_match"
    assert out["results"] == []
    assert len(out["relax_suggestions"]) > 0
