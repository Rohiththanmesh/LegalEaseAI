from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


def extract_json_object(raw_text: str) -> str:
    """Strip markdown code fences and isolate the outermost JSON object."""
    cleaned = _CODE_FENCE_RE.sub("", raw_text.strip()).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def _raw_generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_model: type[BaseModel],
        temperature: float = 0.0,
    ) -> str:
        """Execute provider call and return raw JSON text."""

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_model: type[T],
        temperature: float = 0.0,
        max_retries: int = 2,
    ) -> T:
        """Call the LLM and strictly validate the response against a Pydantic schema."""
        last_error: Exception | None = None
        prompt = user_prompt

        for attempt in range(max_retries + 1):
            raw = await self._raw_generate_json(
                system_prompt=system_prompt,
                user_prompt=prompt,
                schema_model=schema_model,
                temperature=temperature,
            )
            try:
                json_text = extract_json_object(raw)
                parsed = json.loads(json_text)
                return schema_model.model_validate(parsed)
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                if attempt >= max_retries:
                    break
                schema_json = json.dumps(schema_model.model_json_schema())
                prompt = (
                    f"{user_prompt}\n\n"
                    f"IMPORTANT: Your previous response did not match the required JSON schema.\n"
                    f"Validation error: {exc}\n"
                    f"Return ONLY valid JSON conforming strictly to this schema:\n{schema_json}"
                )

        raise RuntimeError(
            f"{self.name} failed to return valid JSON for {schema_model.__name__}: {last_error}"
        )


class EmbeddingProvider(ABC):
    name: str = "base"
    dimension: int = 768

    @abstractmethod
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of document texts."""

    async def embed_query(self, query: str) -> list[float]:
        vectors = await self.embed_texts([query])
        return vectors[0]
