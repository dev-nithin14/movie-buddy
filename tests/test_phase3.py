"""Phase 3 unit tests: FastEmbed ONNX + persisted ChromaDB in data/chroma/."""

from src.embed_store import CHROMA_DIR, get_chroma_collection, sanity_query


def test_chroma_collection_populated():
    assert CHROMA_DIR.is_dir()
    collection = get_chroma_collection()
    assert collection.count() == 3000


def test_sanity_query_returns_relevant_metadata():
    out = sanity_query("lighthearted comedy about college friendship", n_results=3)
    metas = out["results"]["metadatas"][0]
    assert len(metas) == 3
    for m in metas:
        assert m["title_id"]
        assert m["title"]
        assert m["tmdb_url"]
        assert m["certification_in"] != ""
