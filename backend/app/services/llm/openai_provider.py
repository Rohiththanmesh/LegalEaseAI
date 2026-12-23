from __future__ import annotations

import json

from openai import AsyncOpenAI
from pydantic import BaseModel

from app.core.config import get_settings
from app.services.llm.base import EmbeddingProvider, LLMProvider


class OpenAILLMProvider(LLMProvider):
    """OpenAI JSON-output provider."""

    name = "openai"

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        settings = get_settings()
        self.api_key = api_key or settings.openai_api_key
        self.model = model or settings.openai_model
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY is not configured.")
        self._client = AsyncOpenAI(api_key=self.api_key)

    async def _raw_generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_model: type[BaseModel],
        temperature: float = 0.0,
    ) -> str:
        schema_text = json.dumps(schema_model.model_json_schema())
        response = await self._client.chat.completions.create(
            model=self.model,
            temperature=temperature,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"{system_prompt}\n\n"
                        f"Respond ONLY with valid JSON matching this schema:\n{schema_text}"
                    ),
                },
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content or "{}"


class OpenAIEmbeddingProvider(EmbeddingProvider):
    name = "openai"

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        settings = get_settings()
        self.api_key = api_key or settings.openai_api_key
        self.model = model or settings.openai_embedding_model
        self.dimension = settings.embedding_dimension
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY is not configured for embeddings.")
        self._client = AsyncOpenAI(api_key=self.api_key)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for i in range(0, len(texts), 100):
            batch = texts[i : i + 100]
            resp = await self._client.embeddings.create(
                model=self.model,
                input=batch,
                dimensions=self.dimension,
            )
            vectors.extend(item.embedding for item in resp.data)
        return vectors
