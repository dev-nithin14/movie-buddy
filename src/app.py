"""Phase 7: Lightweight FastAPI server connecting ui/index.html to Movie Buddy."""

import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel
import uvicorn
from src.generate import generate_response


ROOT = Path(__file__).resolve().parent.parent
UI_INDEX = ROOT / "ui" / "index.html"

app = FastAPI(title="Movie Buddy", version="1.0.0")


class ChatRequest(BaseModel):
    query: str


def _serialize_cards(retrieval_out: dict) -> list[dict]:
    cards = []
    for item in retrieval_out.get("results", []):
        m = item.get("metadata", {})
        cards.append(
            {
                "title_id": m.get("title_id", ""),
                "title": m.get("title", ""),
                "type": m.get("type", "Movie"),
                "release_year": m.get("release_year", ""),
                "language": m.get("language", ""),
                "runtime_min": m.get("runtime_min"),
                "seasons": m.get("seasons"),
                "rating": m.get("rating"),
                "certification_in": m.get("certification_in", "Unknown"),
                "hook": m.get("hook", ""),
                "overview": m.get("overview", ""),
                "poster_url": m.get("poster_url", ""),
                "tmdb_url": m.get("tmdb_url", ""),
                "where_to_watch": item.get("where_to_watch", []),
            }
        )
    return cards


@app.get("/")
def serve_ui():
    """Serve the single-page Movie Buddy UI."""
    return FileResponse(UI_INDEX)


@app.get("/health")
def health():
    """Health check endpoint for Render."""
    return {"status": "ok"}


@app.post("/api/chat")
def chat(req: ChatRequest):
    """Run Phase 6 guardrails + Phase 4 retrieval + Phase 5 Groq generation."""
    out = generate_response(req.query, top_k=5)
    retrieval = out.get("retrieval", {})
    return {
        "status": out.get("status", "ok"),
        "query": req.query,
        "answer": out.get("answer", ""),
        "cards": _serialize_cards(retrieval),
        "relax_suggestions": retrieval.get("relax_suggestions", []),
        "latency_sec": out.get("latency_sec", 0.0),
    }


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("src.app:app", host="0.0.0.0", port=port)
