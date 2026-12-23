from __future__ import annotations

import json

from anthropic import AsyncAnthropic
from pydantic import BaseModel

from app.core.config import get_settings
from app.services.llm.base import LLMProvider


class AnthropicLLMProvider(LLMProvider):
    """Anthropic Claude structured JSON output via forced tool use."""

    name = "anthropic"

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        settings = get_settings()
        self.api_key = api_key or settings.anthropic_api_key
        self.model = model or settings.anthropic_model
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY is not configured.")
        self._client = AsyncAnthropic(api_key=self.api_key)

    async def _raw_generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_model: type[BaseModel],
        temperature: float = 0.0,
    ) -> str:
        tool_name = f"emit_{schema_model.__name__.lower()}"
        response = await self._client.messages.create(
            model=self.model,
            max_tokens=4096,
            temperature=temperature,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
            tools=[
                {
                    "name": tool_name,
                    "description": f"Return structured output conforming to {schema_model.__name__}",
                    "input_schema": schema_model.model_json_schema(),
                }
            ],
            tool_choice={"type": "tool", "name": tool_name},
        )
        for block in response.content:
            if getattr(block, "type", None) == "tool_use":
                return json.dumps(block.input)
        return "{}"
