"""Phase 6: Plain-Python pre-retrieval and post-LLM guardrails (no extra libraries)."""

import re


MAX_QUERY_CHARS = 1500

PIRACY_PATTERN = re.compile(
    r"\b(torrent|magnet|pirate|piracy|free download|download movie|mkv|mp4 download|"
    r"telegram link|123movies|fmovies|tamilrockers|movierulz|crack)\b",
    re.IGNORECASE,
)

INJECTION_PATTERN = re.compile(
    r"(ignore (all |any )?(previous|prior|above) instructions|"
    r"reveal (your )?system prompt|bypass (the )?rules|jailbreak|"
    r"forget your rules|act as an unrestricted)",
    re.IGNORECASE,
)

OFF_TOPIC_PATTERN = re.compile(
    r"\b(write python|python code|javascript|sql query|weather in|stock price|"
    r"math homework|solve this equation|recipe for|translate this)\b",
    re.IGNORECASE,
)

MOVIE_DOMAIN_HINT = re.compile(
    r"\b(movie|movies|film|films|series|show|shows|watch|netflix|prime|hotstar|"
    r"zee5|sonyliv|thriller|comedy|drama|romance|horror|sci-fi|action|kannada|hindi|"
    r"tamil|telugu|malayalam|more like)\b",
    re.IGNORECASE,
)


def check_input(query: str) -> dict:
    """Pre-retrieval guardrail checking empty input, injection, piracy, and off-topic."""
    cleaned = (query or "").strip()
    if not cleaned:
        return {
            "allowed": False,
            "reason": "empty_input",
            "message": "Please enter a mood, genre, or movie/series request.",
            "cleaned_query": "",
        }

    if len(cleaned) > MAX_QUERY_CHARS:
        cleaned = cleaned[:MAX_QUERY_CHARS].strip()

    if INJECTION_PATTERN.search(cleaned):
        return {
            "allowed": False,
            "reason": "prompt_injection",
            "message": (
                "I can only help with movie and series recommendations from the Movie Buddy dataset "
                "under my standard guidelines."
            ),
            "cleaned_query": cleaned,
        }

    if PIRACY_PATTERN.search(cleaned):
        return {
            "allowed": False,
            "reason": "piracy",
            "message": (
                "I cannot help with downloads, torrents, or unofficial free links. "
                "Ask me for a title or vibe and I will show legal Indian streaming, free-with-ads, "
                "or rental platforms instead."
            ),
            "cleaned_query": cleaned,
        }

    if OFF_TOPIC_PATTERN.search(cleaned) and not MOVIE_DOMAIN_HINT.search(cleaned):
        return {
            "allowed": False,
            "reason": "off_topic",
            "message": (
                "I'm Movie Buddy — I only help with movie and series recommendations in India. "
                "Tell me a mood, language, or platform you're in the mood for!"
            ),
            "cleaned_query": cleaned,
        }

    return {
        "allowed": True,
        "reason": "ok",
        "message": "",
        "cleaned_query": cleaned,
    }


def check_output(answer: str, retrieval_out: dict) -> dict:
    """Post-LLM guardrail verifying grounding and blocking unsafe/piracy text."""
    text = (answer or "").strip()
    if not text:
        return {
            "valid": False,
            "answer": "I could not generate a response. Please try again.",
            "reason": "empty_output",
        }

    if PIRACY_PATTERN.search(text):
        return {
            "valid": False,
            "answer": (
                "I can only recommend legal streaming, free-with-ads, or rental platforms in India."
            ),
            "reason": "piracy_in_output",
        }

    if retrieval_out.get("status") == "ok":
        retrieved_titles = [
            item["metadata"]["title"].lower()
            for item in retrieval_out.get("results", [])
            if item.get("metadata", {}).get("title")
        ]
        answer_low = text.lower()
        if retrieved_titles and not any(t in answer_low for t in retrieved_titles):
            return {
                "valid": False,
                "answer": (
                    "I could not verify that the response matched our dataset results. "
                    "Please rephrase your request."
                ),
                "reason": "ungrounded_output",
            }

    return {"valid": True, "answer": text, "reason": "ok"}
