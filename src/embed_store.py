"""Phase 3: Embed chunks with FastEmbed (BAAI/bge-small-en-v1.5 ONNX) and store in ChromaDB."""

import json
import time
from pathlib import Path
import chromadb
from fastembed import TextEmbedding


ROOT = Path(__file__).resolve().parent.parent
CHUNKS_PATH = ROOT / "data" / "processed" / "chunks.jsonl"
CHROMA_DIR = ROOT / "data" / "chroma"
COLLECTION_NAME = "movie_buddy_titles"
EMBED_MODEL_NAME = "BAAI/bge-small-en-v1.5"


def load_chunks(chunks_path: Path = CHUNKS_PATH) -> list[dict]:
    """Load all entity-level chunks from data/processed/chunks.jsonl."""
    with open(chunks_path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def get_embedding_model(model_name: str = EMBED_MODEL_NAME) -> TextEmbedding:
    """Initialize local CPU ONNX FastEmbed model (no PyTorch)."""
    return TextEmbedding(model_name=model_name)


def get_chroma_collection(
    chroma_dir: Path = CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
):
    """Return persistent ChromaDB collection configured for cosine similarity."""
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def run_phase3(
    chunks_path: Path = CHUNKS_PATH,
    chroma_dir: Path = CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
    batch_size: int = 250,
) -> dict:
    """Embed all chunks and upsert them with metadata into data/chroma/."""
    t0 = time.perf_counter()
    chunks = load_chunks(chunks_path)
    model = get_embedding_model()
    collection = get_chroma_collection(chroma_dir, collection_name)

    documents = [c["document"] for c in chunks]
    ids = [c["id"] for c in chunks]
    metadatas = [c["metadata"] for c in chunks]

    embeddings = [vec.tolist() for vec in model.embed(documents, batch_size=128)]

    for start in range(0, len(chunks), batch_size):
        end = start + batch_size
        collection.upsert(
            ids=ids[start:end],
            embeddings=embeddings[start:end],
            documents=documents[start:end],
            metadatas=metadatas[start:end],
        )

    elapsed = time.perf_counter() - t0
    return {
        "count": collection.count(),
        "chroma_dir": str(chroma_dir),
        "collection_name": collection_name,
        "elapsed_sec": round(elapsed, 2),
    }


def sanity_query(
    query: str = "Something light about friendship, Kannada",
    n_results: int = 5,
    chroma_dir: Path = CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
) -> dict:
    """Run a quick similarity query against the persisted ChromaDB collection."""
    model = get_embedding_model()
    collection = get_chroma_collection(chroma_dir, collection_name)

    t0 = time.perf_counter()
    q_vec = next(model.embed([query])).tolist()
    results = collection.query(
        query_embeddings=[q_vec],
        n_results=n_results,
        include=["metadatas", "distances"],
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {"results": results, "elapsed_ms": round(elapsed_ms, 2)}


if __name__ == "__main__":
    summary = run_phase3()
    print("=== Phase 3 Summary ===")
    print(json.dumps(summary, indent=2))

    q_out = sanity_query("light heartwarming movie about friendship")
    print(f"\n=== Sanity Query ({q_out['elapsed_ms']} ms) ===")
    metas = q_out["results"]["metadatas"][0]
    dists = q_out["results"]["distances"][0]
    for m, d in zip(metas, dists):
        print(
            f"- {m['title']} ({m.get('release_year')}, {m['language']}, {m['type']}) "
            f"| cert={m['certification_in']} | dist={d:.4f}"
        )
