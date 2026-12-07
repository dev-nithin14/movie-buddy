"""Phase 5 unit tests: Groq generation config, grounding, and zero-match handling."""

from types import SimpleNamespace
from src.generate import (
    GROQ_MAX_TOKENS,
    GROQ_MODEL,
    GROQ_TEMPERATURE,
    SYSTEM_PROMPT,
    generate_response,
)


class _MockGroqClient:
    def __init__(self, reply_text: str):
        self.reply_text = reply_text
        self.last_kwargs = None
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )

    def _create(self, **kwargs):
        self.last_kwargs = kwargs
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.reply_text))]
        )


def test_groq_config_values():
    assert GROQ_MODEL == "openai/gpt-oss-20b"
    assert GROQ_TEMPERATURE == 0.2
    assert GROQ_MAX_TOKENS == 500
    assert "RETRIEVED_RESULTS" in SYSTEM_PROMPT
    assert "No spoilers" in SYSTEM_PROMPT


def test_scenario_grounded_recommendation():
    mock_client = _MockGroqClient(
        "1. RadhaKrishn (Series, 2018, Hindi) - Free on JioHotstar (as of 2026-11-21)."
    )
    out = generate_response(
        "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch",
        top_k=5,
        client=mock_client,
    )
    assert out["status"] == "ok"
    assert out["model"] == "openai/gpt-oss-20b"
    assert mock_client.last_kwargs["temperature"] == 0.2
    assert mock_client.last_kwargs["max_tokens"] == 500
    assert "RadhaKrishn" in out["answer"]


def test_scenario_zero_match_relaxation():
    mock_client = _MockGroqClient(
        "Nothing in the 3,000-title dataset matched all filters. Try relaxing free_to_watch or era."
    )
    out = generate_response(
        "1990s Kannada sci-fi series under 30 min free on Apple TV",
        top_k=5,
        client=mock_client,
    )
    assert out["status"] == "no_match"
    assert "relax" in out["answer"].lower()
