"""Build the configured LLM provider."""

from __future__ import annotations

from app.config import Settings
from app.llm.base import LLMProvider


def make_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "openai":
        if not settings.openai_api_key:
            raise ValueError("LLM_PROVIDER=openai requires OPENAI_API_KEY.")
        from app.llm.openai_provider import OpenAIProvider

        return OpenAIProvider(
            settings.openai_api_key, settings.openai_chat_model, settings.openai_embed_model
        )
    from app.llm.mock_provider import MockProvider

    return MockProvider(stream_delay_ms=settings.mock_stream_delay_ms)
