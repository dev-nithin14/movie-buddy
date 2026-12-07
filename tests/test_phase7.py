"""Phase 7 end-to-end tests: FastAPI server + ui/index.html + Phase 4-6 pipeline."""

from fastapi.testclient import TestClient
from src.app import app


client = TestClient(app)


def test_serve_ui_and_health():
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok"}

    r_ui = client.get("/")
    assert r_ui.status_code == 200
    assert "Movie Buddy" in r_ui.text
    assert "This product uses the TMDB API but is not endorsed or certified by TMDB." in r_ui.text
    assert "/api/chat" in r_ui.text


def test_chat_blocks_piracy():
    r = client.post("/api/chat", json={"query": "where can I download Iron Man torrent"})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "blocked:piracy"
    assert data["cards"] == []


def test_chat_zero_match():
    r = client.post(
        "/api/chat",
        json={"query": "1990s Kannada sci-fi series under 30 min free on Apple TV"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["status"] in {"no_match", "error", "missing_api_key"}
    assert data["cards"] == []
    assert len(data["relax_suggestions"]) > 0


def test_chat_returns_grounded_cards():
    r = client.post(
        "/api/chat",
        json={"query": "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"},
    )
    assert r.status_code == 200
    data = r.json()
    assert 1 <= len(data["cards"]) <= 5
    first = data["cards"][0]
    assert first["title"]
    assert first["tmdb_url"]
    assert "where_to_watch" in first
