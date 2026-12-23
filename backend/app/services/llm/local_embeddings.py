from __future__ import annotations

import asyncio
import logging
from functools import lru_cache

from app.core.config import get_settings
from app.services.llm.base import EmbeddingProvider

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _load_model(model_name: str):
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore[import-untyped]
    except ImportError as exc:
        raise RuntimeError(
            "Local sentence-transformers fallback is not installed. "
            "Install 'legalease-backend[local-ml]' or configure GEMINI_API_KEY / OPENAI_API_KEY."
        ) from exc
    logger.info("Loading local embedding model: %s", model_name)
    return SentenceTransformer(model_name)


class LocalEmbeddingProvider(EmbeddingProvider):
    """Local sentence-transformers embedding fallback (default BAAI/bge-base-en-v1.5, 768 dims)."""

    name = "local"

    def __init__(self, model_name: str | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.local_embedding_model
        self.dimension = settings.embedding_dimension

    def _encode_sync(self, texts: list[str]) -> list[list[float]]:
        model = _load_model(self.model_name)
        embeddings = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        vectors: list[list[float]] = []
        for vec in embeddings:
            values = [float(x) for x in vec.tolist()]
            # Pad or truncate only if a custom local model differs from target dim
            if len(values) < self.dimension:
                values.extend([0.0] * (self.dimension - len(values)))
            elif len(values) > self.dimension:
                values = values[: self.dimension]
            vectors.append(values)
        return vectors

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return await asyncio.to_thread(self._encode_sync, texts)

    async def embed_query(self, query: str) -> list[float]:
        # BGE models benefit from retrieval instruction prefix on queries
        prefixed = (
            f"Represent this sentence for searching relevant passages: {query}"
            if "bge" in self.model_name.lower()
            else query
        )
        return (await asyncio.to_thread(self._encode_sync, [prefixed]))[0]
