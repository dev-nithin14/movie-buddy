"""Phase 2 unit tests: entity-level chunking and ChromaDB metadata validity."""

import json
from src.chunk_data import CHUNKS_PATH, run_phase2


def test_phase2_chunks():
    chunks = run_phase2()
    assert len(chunks) == 3000
    assert CHUNKS_PATH.is_file()

    lines = CHUNKS_PATH.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3000

    seen_ids = set()
    for line in lines:
        chunk = json.loads(line)
        cid = chunk["id"]
        doc = chunk["document"]
        meta = chunk["metadata"]

        assert cid and cid not in seen_ids
        seen_ids.add(cid)
        assert isinstance(doc, str) and len(doc) > 0
        assert meta["certification_in"] != ""

        for k, v in meta.items():
            assert isinstance(v, (str, int, float, bool)), f"Invalid type for {k}: {type(v)}"
