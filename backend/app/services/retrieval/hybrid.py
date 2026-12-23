from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import Chunk, Clause, Document, DocumentPage
from app.services.llm.factory import get_embedding_provider
from app.services.retrieval.reranker import RerankCandidate, get_reranker

logger = logging.getLogger(__name__)
_WORD_RE = re.compile(r"[a-z0-9]+")


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_name: str
    clause_id: str | None
    clause_number: str | None
    clause_heading: str | None
    is_ambiguous: bool
    is_jurisdiction_dependent: bool
    page_start: int
    page_end: int
    content: str
    bboxes: list[dict[str, Any]] = field(default_factory=list)
    low_confidence_pages: list[int] = field(default_factory=list)
    ocr_confidence: float | None = None
    fts_rank: int | None = None
    vector_rank: int | None = None
    rrf_score: float = 0.0
    rerank_score: float = 0.0


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _bm25_lexical_score(query_tokens: list[str], doc_text: str) -> float:
    if not query_tokens:
        return 0.0
    words = _WORD_RE.findall(doc_text.lower())
    if not words:
        return 0.0
    tf: dict[str, int] = {}
    for w in words:
        tf[w] = tf.get(w, 0) + 1
    doc_len = len(words)
    score = 0.0
    k1 = 1.5
    b = 0.75
    avgdl = 120.0
    for q in set(query_tokens):
        freq = tf.get(q, 0)
        if freq > 0:
            score += (freq * (k1 + 1.0)) / (freq + k1 * (1.0 - b + b * (doc_len / avgdl)))
    return score


async def _fts_search(
    db: AsyncSession,
    user_id: UUID,
    document_ids: list[UUID],
    query: str,
    limit: int = 20,
) -> list[tuple[Chunk, Document, Clause | None, float]]:
    if get_settings().is_sqlite:
        rows = (
            await db.execute(
                select(Chunk, Document, Clause)
                .join(Document, Chunk.document_id == Document.id)
                .outerjoin(Clause, Chunk.clause_id == Clause.id)
                .where(Document.user_id == user_id, Chunk.document_id.in_(document_ids))
            )
        ).all()
        q_tokens = _WORD_RE.findall(query.lower())
        scored = [
            (r[0], r[1], r[2], _bm25_lexical_score(q_tokens, r[0].content))
            for r in rows
        ]
        scored = [item for item in scored if item[3] > 0.0]
        scored.sort(key=lambda x: x[3], reverse=True)
        return scored[:limit]

    ts_query = func.websearch_to_tsquery("english", query)
    rank_expr = func.ts_rank_cd(Chunk.search_vector, ts_query)
    stmt = (
        select(Chunk, Document, Clause, rank_expr.label("fts_score"))
        .join(Document, Chunk.document_id == Document.id)
        .outerjoin(Clause, Chunk.clause_id == Clause.id)
        .where(
            Document.user_id == user_id,
            Chunk.document_id.in_(document_ids),
            Chunk.search_vector.op("@@")(ts_query),
        )
        .order_by(rank_expr.desc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    return [(r[0], r[1], r[2], float(r[3] or 0.0)) for r in rows]


async def _vector_search(
    db: AsyncSession,
    user_id: UUID,
    document_ids: list[UUID],
    query_embedding: list[float],
    limit: int = 20,
) -> list[tuple[Chunk, Document, Clause | None, float]]:
    if get_settings().is_sqlite:
        rows = (
            await db.execute(
                select(Chunk, Document, Clause)
                .join(Document, Chunk.document_id == Document.id)
                .outerjoin(Clause, Chunk.clause_id == Clause.id)
                .where(
                    Document.user_id == user_id,
                    Chunk.document_id.in_(document_ids),
                    Chunk.embedding.is_not(None),
                )
            )
        ).all()
        scored = [
            (r[0], r[1], r[2], 1.0 - _cosine_similarity(query_embedding, list(r[0].embedding or [])))
            for r in rows
            if r[0].embedding
        ]
        scored.sort(key=lambda x: x[3])
        return scored[:limit]

    distance_expr = Chunk.embedding.cosine_distance(query_embedding)
    stmt = (
        select(Chunk, Document, Clause, distance_expr.label("distance"))
        .join(Document, Chunk.document_id == Document.id)
        .outerjoin(Clause, Chunk.clause_id == Clause.id)
        .where(
            Document.user_id == user_id,
            Chunk.document_id.in_(document_ids),
            Chunk.embedding.is_not(None),
        )
        .order_by(distance_expr.asc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    return [(r[0], r[1], r[2], float(r[3] or 1.0)) for r in rows]


async def hybrid_retrieve(
    db: AsyncSession,
    user_id: UUID,
    document_ids: list[UUID],
    query: str,
    top_k: int = 6,
    rrf_k: int = 60,
) -> list[RetrievedChunk]:
    """Hybrid search combining FTS/BM25 + vector cosine similarity via RRF + reranker."""
    if not document_ids or not query.strip():
        return []

    fts_rows = await _fts_search(db, user_id, document_ids, query, limit=24)

    vec_rows: list[tuple[Chunk, Document, Clause | None, float]] = []
    try:
        embedder = get_embedding_provider()
        q_vec = await embedder.embed_query(query)
        vec_rows = await _vector_search(db, user_id, document_ids, q_vec, limit=24)
    except Exception as exc:
        logger.warning("Vector search skipped (using lexical/FTS): %s", exc)

    by_id: dict[str, RetrievedChunk] = {}

    def _upsert(chunk: Chunk, doc: Document, clause: Clause | None) -> RetrievedChunk:
        cid = str(chunk.id)
        if cid not in by_id:
            by_id[cid] = RetrievedChunk(
                chunk_id=cid,
                document_id=str(doc.id),
                document_name=doc.filename,
                clause_id=str(clause.id) if clause else None,
                clause_number=clause.clause_number if clause else None,
                clause_heading=clause.heading if clause else None,
                is_ambiguous=bool(clause.is_ambiguous) if clause else False,
                is_jurisdiction_dependent=bool(clause.is_jurisdiction_dependent) if clause else False,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                content=chunk.content,
                bboxes=chunk.bboxes_json or [],
                low_confidence_pages=list(doc.low_confidence_pages or []),
                ocr_confidence=doc.ocr_confidence,
            )
        return by_id[cid]

    for rank, (chunk, doc, clause, _score) in enumerate(fts_rows, start=1):
        rec = _upsert(chunk, doc, clause)
        rec.fts_rank = rank
        rec.rrf_score += 1.0 / (rrf_k + rank)

    for rank, (chunk, doc, clause, _dist) in enumerate(vec_rows, start=1):
        rec = _upsert(chunk, doc, clause)
        rec.vector_rank = rank
        rec.rrf_score += 1.0 / (rrf_k + rank)

    if not by_id:
        fallback_rows = (
            await db.execute(
                select(Chunk, Document, Clause)
                .join(Document, Chunk.document_id == Document.id)
                .outerjoin(Clause, Chunk.clause_id == Clause.id)
                .where(Document.user_id == user_id, Chunk.document_id.in_(document_ids))
                .order_by(Chunk.chunk_index.asc())
                .limit(top_k)
            )
        ).all()
        for rank, (chunk, doc, clause) in enumerate(fallback_rows, start=1):
            rec = _upsert(chunk, doc, clause)
            rec.rrf_score = 1.0 / (rrf_k + rank)

    max_rrf = max((c.rrf_score for c in by_id.values()), default=1.0) or 1.0
    candidates = [
        RerankCandidate(
            chunk_id=rec.chunk_id,
            content=rec.content,
            base_score=rec.rrf_score / max_rrf,
            payload={"rec": rec},
        )
        for rec in by_id.values()
    ]

    reranker = get_reranker()
    reranked = await reranker.rerank(query, candidates, top_k=top_k)

    results: list[RetrievedChunk] = []
    for cand in reranked:
        rec = cand.payload["rec"]
        rec.rerank_score = cand.rerank_score
        results.append(rec)

    if results:
        doc_uuids = list({UUID(r.document_id) for r in results})
        ocr_pages = (
            await db.execute(
                select(DocumentPage.document_id, DocumentPage.page_number, DocumentPage.ocr_confidence)
                .where(
                    DocumentPage.document_id.in_(doc_uuids),
                    DocumentPage.is_low_confidence.is_(True),
                )
            )
        ).all()
        low_by_doc: dict[str, set[int]] = {}
        for d_id, pnum, _conf in ocr_pages:
            low_by_doc.setdefault(str(d_id), set()).add(int(pnum))
        for rec in results:
            low_set = low_by_doc.get(rec.document_id, set())
            if low_set:
                rec.low_confidence_pages = sorted(
                    p for p in range(rec.page_start, rec.page_end + 1) if p in low_set
                )

    return results
