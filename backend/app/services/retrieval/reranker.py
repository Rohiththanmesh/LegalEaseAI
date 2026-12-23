from __future__ import annotations

import asyncio
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass
class RerankCandidate:
    chunk_id: str
    content: str
    base_score: float
    payload: dict[str, Any]
    rerank_score: float = 0.0


class Reranker(ABC):
    name: str = "base"

    @abstractmethod
    async def rerank(
        self,
        query: str,
        candidates: list[RerankCandidate],
        top_k: int = 6,
    ) -> list[RerankCandidate]:
        """Score and sort candidates by relevance to query."""


class LexicalOverlapReranker(Reranker):
    """Lightweight deterministic fallback reranker combining query-term coverage with RRF score."""

    name = "lexical_fallback"

    async def rerank(
        self,
        query: str,
        candidates: list[RerankCandidate],
        top_k: int = 6,
    ) -> list[RerankCandidate]:
        q_tokens = set(_TOKEN_RE.findall(query.lower()))
        for cand in candidates:
            c_tokens = set(_TOKEN_RE.findall(cand.content.lower()))
            overlap = (len(q_tokens & c_tokens) / len(q_tokens)) if q_tokens else 0.0
            cand.rerank_score = round(0.65 * overlap + 0.35 * cand.base_score, 4)
        ranked = sorted(candidates, key=lambda c: c.rerank_score, reverse=True)
        return ranked[:top_k]


@lru_cache(maxsize=1)
def _load_cross_encoder(model_name: str):
    from sentence_transformers import CrossEncoder  # type: ignore[import-untyped]

    logger.info("Loading local cross-encoder reranker: %s", model_name)
    return CrossEncoder(model_name)


class LocalCrossEncoderReranker(Reranker):
    """Cross-encoder reranker (default BAAI/bge-reranker-base) with graceful fallback."""

    name = "local_cross_encoder"

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or get_settings().local_reranker_model

    def _predict_sync(self, query: str, texts: list[str]) -> list[float]:
        model = _load_cross_encoder(self.model_name)
        pairs = [(query, t) for t in texts]
        scores = model.predict(pairs)
        return [float(s) for s in scores]

    async def rerank(
        self,
        query: str,
        candidates: list[RerankCandidate],
        top_k: int = 6,
    ) -> list[RerankCandidate]:
        if not candidates:
            return []
        try:
            raw_scores = await asyncio.to_thread(
                self._predict_sync, query, [c.content for c in candidates]
            )
            # Sigmoid-normalize logits into [0, 1] for calibrated display
            import math

            for cand, logit in zip(candidates, raw_scores, strict=False):
                cand.rerank_score = round(1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, logit)))), 4)
            return sorted(candidates, key=lambda c: c.rerank_score, reverse=True)[:top_k]
        except Exception as exc:
            logger.warning("Local cross-encoder unavailable (%s); using lexical fallback.", exc)
            return await LexicalOverlapReranker().rerank(query, candidates, top_k=top_k)


class CohereReranker(Reranker):
    name = "cohere"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    async def rerank(
        self,
        query: str,
        candidates: list[RerankCandidate],
        top_k: int = 6,
    ) -> list[RerankCandidate]:
        if not candidates:
            return []
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                "https://api.cohere.com/v2/rerank",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": "rerank-v3.5",
                    "query": query,
                    "documents": [c.content for c in candidates],
                    "top_n": min(top_k, len(candidates)),
                },
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])

        ordered: list[RerankCandidate] = []
        for item in results:
            idx = int(item["index"])
            cand = candidates[idx]
            cand.rerank_score = round(float(item.get("relevance_score", 0.0)), 4)
            ordered.append(cand)
        return ordered


def get_reranker() -> Reranker:
    settings = get_settings()
    if settings.reranker_provider == "cohere" and settings.cohere_api_key:
        return CohereReranker(settings.cohere_api_key)
    if settings.reranker_provider == "local":
        return LocalCrossEncoderReranker()
    return LexicalOverlapReranker()
