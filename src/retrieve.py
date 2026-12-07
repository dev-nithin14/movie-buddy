"""Phase 4: Deterministic (zero-LLM) hybrid retrieval over ChromaDB."""

from dataclasses import dataclass, field
from functools import lru_cache
import json
from pathlib import Path
import re
from src.embed_store import (
    CHROMA_DIR,
    COLLECTION_NAME,
    get_chroma_collection,
    get_embedding_model,
)


ROOT = Path(__file__).resolve().parent.parent
WTW_LOOKUP_PATH = ROOT / "data" / "processed" / "where_to_watch_lookup.json"

LANGUAGE_ALIASES = {
    "english": "English",
    "hollywood": "English",
    "hindi": "Hindi",
    "bollywood": "Hindi",
    "kannada": "Kannada",
    "sandalwood": "Kannada",
    "tamil": "Tamil",
    "kollywood": "Tamil",
    "telugu": "Telugu",
    "tollywood": "Telugu",
    "malayalam": "Malayalam",
    "mollywood": "Malayalam",
    "korean": "Korean",
    "japanese": "Japanese",
    "spanish": "Spanish",
    "french": "French",
}

PLATFORM_ALIASES = {
    "netflix": "Netflix",
    "prime video": "Amazon Prime Video",
    "amazon prime": "Amazon Prime Video",
    "prime": "Amazon Prime Video",
    "jiohotstar": "JioHotstar",
    "hotstar": "JioHotstar",
    "disney+ hotstar": "JioHotstar",
    "zee5": "ZEE5",
    "sonyliv": "SonyLIV",
    "sony liv": "SonyLIV",
    "apple tv": "Apple TV",
    "youtube": "YouTube",
    "sun nxt": "Sun NXT",
    "mx player": "MX Player",
    "aha": "aha",
    "lionsgate": "Lionsgate Play",
}

AVOID_NOTE_MAP = {
    "gore": "Gore",
    "violence": "Violence",
    "violent": "Violence",
    "sexual": "Sexual content",
    "nudity": "Sexual content",
    "drugs": "Drugs",
    "suicide": "Suicide or self harm",
    "self harm": "Suicide or self harm",
    "strong language": "Strong language",
    "profanity": "Strong language",
}


@dataclass
class ParsedQuery:
    raw_query: str
    vibe_query: str
    media_type: str | None = None
    languages: list[str] = field(default_factory=list)
    era: str | None = None
    runtime_max: int | None = None
    free_to_watch: bool | None = None
    platform_group: str | None = None
    intensity: str | None = None
    watch_with: str | None = None
    avoid_notes: list[str] = field(default_factory=list)
    seed_title: str | None = None


@lru_cache(maxsize=1)
def _cached_model():
    return get_embedding_model()


@lru_cache(maxsize=1)
def _cached_collection():
    return get_chroma_collection(CHROMA_DIR, COLLECTION_NAME)


@lru_cache(maxsize=1)
def _cached_wtw_lookup() -> dict[str, list[dict]]:
    with open(WTW_LOOKUP_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_query(query: str) -> ParsedQuery:
    """Extract structured metadata filters and vibe text without an LLM."""
    q_low = query.lower().strip()
    parsed = ParsedQuery(raw_query=query, vibe_query=query.strip())

    # 1. More like <title>
    m_like = re.search(r"more like\s+([a-z0-9\s:'\-&]+)", q_low)
    if m_like:
        parsed.seed_title = m_like.group(1).strip(" .,!?")

    # 2. Type (Movie vs Series)
    if re.search(r"\b(series|tv show|shows|web series)\b", q_low):
        parsed.media_type = "Series"
    elif re.search(r"\b(movie|movies|film|films)\b", q_low):
        parsed.media_type = "Movie"

    # 3. Languages / industries
    langs = []
    for alias, canonical in LANGUAGE_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q_low) and canonical not in langs:
            langs.append(canonical)
    parsed.languages = langs

    # 4. Era (e.g. 1990s, 2010s)
    m_era = re.search(r"\b(19\d0s|20\d0s)\b", q_low)
    if m_era:
        parsed.era = m_era.group(1)

    # 5. Runtime (e.g. under 2 hours, under 90 mins, under 30 min)
    m_hrs = re.search(r"(?:under|less than|below|<)\s*(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)", q_low)
    m_min = re.search(r"(?:under|less than|below|<)\s*(\d+)\s*(?:minutes?|mins?|min)", q_low)
    if m_hrs:
        parsed.runtime_max = int(float(m_hrs.group(1)) * 60)
    elif m_min:
        parsed.runtime_max = int(m_min.group(1))

    # 6. Free to watch
    if re.search(r"\bfree(?:\s+to\s+watch)?\b", q_low):
        parsed.free_to_watch = True

    # 7. Platform group
    for alias, canonical in PLATFORM_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q_low):
            parsed.platform_group = canonical
            break

    # 8. Intensity
    if re.search(r"\b(light|lighthearted|feel[- ]good)\b", q_low):
        parsed.intensity = "Light"
    elif re.search(r"\b(heavy|dark|intense)\b", q_low):
        parsed.intensity = "Heavy"

    # 9. Watch with
    for ctx in ("family", "friends", "date", "alone"):
        if re.search(rf"\b{ctx}\b", q_low):
            parsed.watch_with = ctx.capitalize()
            break

    # 10. Content notes to avoid (e.g. "no gore", "avoid violence")
    avoid = []
    for kw, note in AVOID_NOTE_MAP.items():
        if re.search(rf"\b(?:no|avoid|without)\s+{re.escape(kw)}\b", q_low) and note not in avoid:
            avoid.append(note)
    parsed.avoid_notes = avoid

    return parsed


def _build_where(parsed: ParsedQuery, ignore: set[str] | None = None) -> dict | None:
    ignore = ignore or set()
    clauses: list[dict] = []

    if parsed.media_type and "type" not in ignore:
        clauses.append({"type": {"$eq": parsed.media_type}})
    if parsed.languages and "language" not in ignore:
        if len(parsed.languages) == 1:
            clauses.append({"language": {"$eq": parsed.languages[0]}})
        else:
            clauses.append({"language": {"$in": parsed.languages}})
    if parsed.era and "era" not in ignore:
        clauses.append({"era": {"$eq": parsed.era}})
    if parsed.runtime_max is not None and "runtime_max" not in ignore:
        clauses.append({"runtime_min": {"$lte": parsed.runtime_max}})
    if parsed.free_to_watch is True and "free_to_watch" not in ignore:
        clauses.append({"free_to_watch": {"$eq": True}})
    if parsed.intensity and "intensity" not in ignore:
        clauses.append({"intensity": {"$eq": parsed.intensity}})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _passes_post_filters(
    meta: dict, parsed: ParsedQuery, ignore: set[str] | None = None
) -> bool:
    ignore = ignore or set()
    if parsed.platform_group and "platform_group" not in ignore:
        if parsed.platform_group not in meta.get("platform_groups", ""):
            return False
    if parsed.watch_with and "watch_with" not in ignore:
        if parsed.watch_with not in meta.get("watch_with", ""):
            return False
    if parsed.avoid_notes and "avoid_notes" not in ignore:
        notes = meta.get("content_notes", "")
        if any(a in notes for a in parsed.avoid_notes):
            return False
    return True


def _find_seed_title(seed_title: str) -> tuple[str | None, str | None]:
    """Find a seed title's title_id and document text in ChromaDB."""
    collection = _cached_collection()
    data = collection.get(include=["metadatas", "documents"])
    target = seed_title.lower().strip()
    for tid, meta, doc in zip(data["ids"], data["metadatas"], data["documents"]):
        t = meta.get("title", "").lower()
        ot = meta.get("original_title", "").lower()
        if t == target or ot == target:
            return tid, doc
    for tid, meta, doc in zip(data["ids"], data["metadatas"], data["documents"]):
        if target in meta.get("title", "").lower():
            return tid, doc
    return None, None


def _run_search(
    q_vec: list[float],
    parsed: ParsedQuery,
    seed_id: str | None,
    ignore: set[str] | None = None,
    n_candidates: int = 50,
) -> list[dict]:
    collection = _cached_collection()
    where = _build_where(parsed, ignore=ignore)
    res = collection.query(
        query_embeddings=[q_vec],
        where=where,
        n_results=n_candidates,
        include=["metadatas", "distances"],
    )
    metas = res["metadatas"][0] if res["metadatas"] else []
    dists = res["distances"][0] if res["distances"] else []

    candidates = []
    for meta, dist in zip(metas, dists):
        if seed_id and meta.get("title_id") == seed_id:
            continue
        if not _passes_post_filters(meta, parsed, ignore=ignore):
            continue
        sim = 1.0 - float(dist)
        rating_boost = 0.02 * (float(meta.get("rating", 0.0)) / 10.0)
        candidates.append(
            {
                "metadata": meta,
                "distance": round(float(dist), 4),
                "score": round(sim + rating_boost, 4),
            }
        )
    candidates.sort(key=lambda x: x["score"], reverse=True)
    return candidates


def retrieve(query: str, top_k: int = 5) -> dict:
    """Run hybrid retrieval and return up to top_k picks or zero-match relaxation tips."""
    parsed = parse_query(query)
    model = _cached_model()
    wtw_lookup = _cached_wtw_lookup()

    seed_id = None
    embed_text = parsed.vibe_query
    if parsed.seed_title:
        seed_id, seed_doc = _find_seed_title(parsed.seed_title)
        if seed_doc:
            embed_text = seed_doc

    q_vec = next(model.embed([embed_text])).tolist()
    candidates = _run_search(q_vec, parsed, seed_id=seed_id)

    if not candidates:
        active_filters = [
            name
            for name, val in [
                ("free_to_watch", parsed.free_to_watch),
                ("runtime_max", parsed.runtime_max),
                ("platform_group", parsed.platform_group),
                ("era", parsed.era),
                ("language", parsed.languages),
                ("type", parsed.media_type),
                ("intensity", parsed.intensity),
                ("watch_with", parsed.watch_with),
            ]
            if val
        ]
        suggestions = []
        for f_name in active_filters:
            relaxed = _run_search(q_vec, parsed, seed_id=seed_id, ignore={f_name})
            if relaxed:
                suggestions.append(f"Relax '{f_name}' -> {len(relaxed)} matches")
        if not suggestions and active_filters:
            suggestions.append(
                "Try relaxing multiple filters: " + ", ".join(active_filters)
            )
        return {
            "status": "no_match",
            "query": query,
            "message": "No titles in the 3,000-title dataset match all of your filters.",
            "relax_suggestions": suggestions,
            "results": [],
        }

    top_picks = candidates[:top_k]
    for item in top_picks:
        tid = item["metadata"]["title_id"]
        item["where_to_watch"] = wtw_lookup.get(tid, [])

    return {
        "status": "ok",
        "query": query,
        "results": top_picks,
    }


if __name__ == "__main__":
    test_questions = [
        "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch",
        "family thriller",
        "1990s Kannada sci-fi series under 30 min free on Apple TV",
    ]
    for i, q in enumerate(test_questions, 1):
        print(f"\n=== Question {i}: {q} ===")
        out = retrieve(q, top_k=5)
        print(f"Status: {out['status']}")
        if out["status"] == "no_match":
            print("Message:", out["message"])
            print("Relax suggestions:", out["relax_suggestions"])
        else:
            for rank, item in enumerate(out["results"], 1):
                m = item["metadata"]
                print(
                    f"  {rank}. {m['title']} ({m.get('release_year')}, {m['language']}, {m['type']}) "
                    f"| score={item['score']} | rating={m.get('rating')} | cert={m['certification_in']}"
                )
