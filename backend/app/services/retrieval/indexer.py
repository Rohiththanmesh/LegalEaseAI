from __future__ import annotations

import asyncio
import logging
import math
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Chunk, Clause, Document
from app.services.llm.factory import get_embedding_provider

logger = logging.getLogger(__name__)


def _estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4))


def split_clause_into_chunks(
    text: str,
    max_chars: int = 1400,
    overlap_chars: int = 200,
) -> list[str]:
    """Split long clauses cleanly along paragraph/sentence boundaries with overlap."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    total = len(cleaned)
    while start < total:
        end = min(total, start + max_chars)
        if end < total:
            # Prefer breaking on paragraph, newline, or sentence end
            window = cleaned[start:end]
            for sep in ("\n\n", "\n", ". ", "; ", " "):
                pos = window.rfind(sep)
                if pos > max_chars // 2:
                    end = start + pos + len(sep)
                    break
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= total:
            break
        start = max(end - overlap_chars, start + 1)
    return chunks


def _prefix_header(clause: Clause) -> str:
    parts: list[str] = []
    if clause.clause_number:
        parts.append(clause.clause_number)
    if clause.heading:
        parts.append(clause.heading)
    return " - ".join(parts)


def index_document_chunks_sync(db: Session, doc: Document) -> tuple[int, bool]:
    """Chunk all clauses of a document, compute embeddings, and persist searchable chunks.

    Returns (chunk_count, embedded_bool).
    """
    clauses = (
        db.execute(
            select(Clause)
            .where(Clause.document_id == doc.id)
            .order_by(Clause.order_index.asc())
        )
        .scalars()
        .all()
    )
    if not clauses:
        return 0, False

    db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
    db.flush()

    pending_records: list[dict[str, Any]] = []
    chunk_index = 0
    for clause in clauses:
        pieces = split_clause_into_chunks(clause.original_text)
        header = _prefix_header(clause)
        for piece in pieces:
            content = piece
            if header and not piece.lower().startswith(header.lower()[:20]):
                content = f"{header}\n{piece}"
            pending_records.append(
                {
                    "document_id": doc.id,
                    "clause_id": clause.id,
                    "chunk_index": chunk_index,
                    "page_start": clause.page_start,
                    "page_end": clause.page_end,
                    "content": content,
                    "token_count": _estimate_tokens(content),
                    "bboxes_json": clause.bboxes_json or [],
                }
            )
            chunk_index += 1

    # Embed with configured provider (Gemini default, local sentence-transformers fallback)
    embeddings: list[list[float]] | None = None
    embedded = False
    try:
        embedder = get_embedding_provider()
        embeddings = asyncio.run(
            embedder.embed_texts([r["content"] for r in pending_records])
        )
        embedded = bool(embeddings and len(embeddings) == len(pending_records))
    except Exception as exc:
        logger.warning(
            "Embedding generation unavailable for document %s; indexing FTS-only for now: %s",
            doc.id,
            exc,
        )

    for idx, rec in enumerate(pending_records):
        db.add(
            Chunk(
                document_id=rec["document_id"],
                clause_id=rec["clause_id"],
                chunk_index=rec["chunk_index"],
                page_start=rec["page_start"],
                page_end=rec["page_end"],
                content=rec["content"],
                token_count=rec["token_count"],
                bboxes_json=rec["bboxes_json"],
                embedding=embeddings[idx] if embedded and embeddings else None,
            )
        )

    db.commit()
    return len(pending_records), embedded
