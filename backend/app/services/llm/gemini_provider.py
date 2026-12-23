from __future__ import annotations

import asyncio
import logging
import time

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.core.config import get_settings
from app.services.llm.base import EmbeddingProvider, LLMProvider

logger = logging.getLogger(__name__)


def _is_transient_gemini_error(exc: Exception) -> bool:
    text = str(exc).upper()
    return any(code in text for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED"))


class GeminiLLMProvider(LLMProvider):
    """Google Gemini structured JSON provider via official google-genai SDK."""

    name = "gemini"

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        settings = get_settings()
        self.api_key = api_key or settings.gemini_api_key
        self.model = model or settings.gemini_model
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is not configured.")
        self._client = genai.Client(api_key=self.api_key)

    def _call_sync(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_model: type[BaseModel],
        temperature: float,
    ) -> str:
        delays = (1.5, 3.0, 5.0)
        for attempt in range(len(delays) + 1):
            try:
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=temperature,
                        response_mime_type="application/json",
                        response_schema=schema_model,
                    ),
                )
                return response.text or "{}"
            except Exception as exc:
                if _is_transient_gemini_error(exc) and attempt < len(delays):
                    wait = delays[attempt]
                    logger.warning("Gemini transient error (%s); retrying in %.1fs...", type(exc).__name__, wait)
                    time.sleep(wait)
                    continue
                raise
        return "{}"

    async def _raw_generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_model: type[BaseModel],
        temperature: float = 0.0,
    ) -> str:
        return await asyncio.to_thread(
            self._call_sync, system_prompt, user_prompt, schema_model, temperature
        )


class GeminiEmbeddingProvider(EmbeddingProvider):
    """Gemini embedding provider normalized to EMBEDDING_DIMENSION (default 768)."""

    name = "gemini"

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        settings = get_settings()
        self.api_key = api_key or settings.gemini_api_key
        self.model = model or settings.gemini_embedding_model
        self.dimension = settings.embedding_dimension
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is not configured for embeddings.")
        self._client = genai.Client(api_key=self.api_key)

    def _embed_sync(self, texts: list[str], task_type: str) -> list[list[float]]:
        vectors: list[list[float]] = []
        # Batch in chunks of 50 with brief pacing for Free Tier RPM limits
        for i in range(0, len(texts), 50):
            batch = texts[i : i + 50]
            delays = (2.0, 5.0)
            for attempt in range(len(delays) + 1):
                try:
                    response = self._client.models.embed_content(
                        model=self.model,
                        contents=batch,
                        config=types.EmbedContentConfig(
                            task_type=task_type,
                            output_dimensionality=self.dimension,
                        ),
                    )
                    for emb in response.embeddings:
                        vectors.append(list(emb.values))
                    break
                except Exception as exc:
                    if _is_transient_gemini_error(exc) and attempt < len(delays):
                        time.sleep(delays[attempt])
                        continue
                    raise
        return vectors

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return await asyncio.to_thread(self._embed_sync, texts, "RETRIEVAL_DOCUMENT")

    async def embed_query(self, query: str) -> list[float]:
        vectors = await asyncio.to_thread(self._embed_sync, [query], "RETRIEVAL_QUERY")
        return vectors[0]
