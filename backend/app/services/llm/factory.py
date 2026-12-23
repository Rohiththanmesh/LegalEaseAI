from __future__ import annotations

import logging

from app.core.config import get_settings
from app.services.llm.base import EmbeddingProvider, LLMProvider

logger = logging.getLogger(__name__)


def is_llm_configured() -> bool:
    settings = get_settings()
    if settings.llm_provider == "gemini":
        return bool(settings.gemini_api_key)
    if settings.llm_provider == "openai":
        return bool(settings.openai_api_key)
    if settings.llm_provider == "anthropic":
        return bool(settings.anthropic_api_key)
    return False


def get_llm_provider(provider_name: str | None = None) -> LLMProvider:
    settings = get_settings()
    name = (provider_name or settings.llm_provider).lower()
    if name == "gemini":
        from app.services.llm.gemini_provider import GeminiLLMProvider

        return GeminiLLMProvider()
    if name == "openai":
        from app.services.llm.openai_provider import OpenAILLMProvider

        return OpenAILLMProvider()
    if name == "anthropic":
        from app.services.llm.anthropic_provider import AnthropicLLMProvider

        return AnthropicLLMProvider()
    raise ValueError(f"Unsupported LLM provider: '{name}'")


def get_embedding_provider(provider_name: str | None = None) -> EmbeddingProvider:
    """Return configured embedding provider, falling back to local sentence-transformers."""
    settings = get_settings()
    name = (provider_name or settings.embedding_provider).lower()

    if name == "gemini":
        if settings.gemini_api_key:
            from app.services.llm.gemini_provider import GeminiEmbeddingProvider

            return GeminiEmbeddingProvider()
        logger.warning("GEMINI_API_KEY missing; falling back to local sentence-transformers embeddings.")
        from app.services.llm.local_embeddings import LocalEmbeddingProvider

        return LocalEmbeddingProvider()

    if name == "openai":
        if settings.openai_api_key:
            from app.services.llm.openai_provider import OpenAIEmbeddingProvider

            return OpenAIEmbeddingProvider()
        logger.warning("OPENAI_API_KEY missing; falling back to local sentence-transformers embeddings.")
        from app.services.llm.local_embeddings import LocalEmbeddingProvider

        return LocalEmbeddingProvider()

    if name == "local":
        from app.services.llm.local_embeddings import LocalEmbeddingProvider

        return LocalEmbeddingProvider()

    raise ValueError(f"Unsupported embedding provider: '{name}'")
