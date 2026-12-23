from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import AuditLog, Clause, ClauseTag, Document, DocumentPage
from app.services.clauses.analyzer import analyze_document_clauses, apply_heuristic_defaults
from app.services.clauses.cross_refs import resolve_cross_references
from app.services.clauses.segmenter import segment_pages_into_clauses

logger = logging.getLogger(__name__)


def run_clause_pipeline_sync(db: Session, doc: Document) -> tuple[int, bool]:
    """Segment pages, resolve cross-references, and run LLM simplification/extraction.

    Returns (clause_count, llm_used).
    """
    pages_rows = (
        db.execute(
            select(DocumentPage)
            .where(DocumentPage.document_id == doc.id)
            .order_by(DocumentPage.page_number)
        )
        .scalars()
        .all()
    )
    pages_payload = [
        {
            "page_number": p.page_number,
            "text": p.text,
            "spans_json": p.spans_json or [],
        }
        for p in pages_rows
    ]
    full_text = "\n\n".join(p.text for p in pages_rows if p.text)

    segmented = segment_pages_into_clauses(pages_payload)
    if not segmented:
        return 0, False

    # Replace previous clauses idempotently
    db.execute(delete(Clause).where(Clause.document_id == doc.id))
    db.flush()

    clause_records: list[Clause] = []
    clause_dicts: list[dict[str, Any]] = []

    for seg in segmented:
        cid = uuid.uuid4()
        heuristic = apply_heuristic_defaults(
            {"heading": seg.heading, "original_text": seg.original_text}
        )
        record = Clause(
            id=cid,
            document_id=doc.id,
            clause_number=seg.clause_number,
            heading=seg.heading,
            order_index=seg.order_index,
            tag=heuristic["tag"],
            original_text=seg.original_text,
            page_start=seg.page_start,
            page_end=seg.page_end,
            bboxes_json=seg.bboxes,
            is_ambiguous=heuristic["is_ambiguous"],
            is_jurisdiction_dependent=heuristic["is_jurisdiction_dependent"],
            ambiguity_note=heuristic["ambiguity_note"],
        )
        db.add(record)
        clause_records.append(record)
        clause_dicts.append(
            {
                "id": cid,
                "order_index": seg.order_index,
                "clause_number": seg.clause_number,
                "heading": seg.heading,
                "original_text": seg.original_text,
                "page_start": seg.page_start,
            }
        )

    db.flush()

    # Resolve internal cross-references ("subject to Clause 9", etc.)
    cross_refs_map = resolve_cross_references(clause_dicts)
    for rec in clause_records:
        rec.cross_refs_json = cross_refs_map.get(str(rec.id), [])

    # Commit segmented clauses & release DB write lock BEFORE slow LLM network calls
    pii_enabled = bool(doc.pii_redaction_enabled)
    db.commit()

    # LLM extraction & plain-language simplification
    llm_used = False
    try:
        analyzed_map, doc_summary, llm_used = asyncio.run(
            analyze_document_clauses(
                clauses=clause_dicts,
                full_text=full_text,
                pii_redaction_enabled=pii_enabled,
            )
        )
    except Exception as exc:
        logger.exception("LLM clause analysis failed for document %s; keeping segmented clauses", doc.id)
        analyzed_map = {}
        doc_summary = None
        llm_used = False
        db.add(
            AuditLog(
                user_id=doc.user_id,
                action="document.llm_analysis_failed",
                resource_type="document",
                resource_id=str(doc.id),
                metadata_json={"error": str(exc)[:500]},
            )
        )

    for rec in clause_records:
        item = analyzed_map.get(rec.order_index)
        if item is None:
            continue
        rec.tag = item.tag if isinstance(item.tag, ClauseTag) else ClauseTag.OTHER
        rec.simple_explanation = item.simple_explanation
        rec.what_this_means = item.what_this_means
        rec.obligated_party = item.obligated_party
        rec.risk_level = item.risk_level
        rec.risk_reason = item.risk_reason
        rec.is_ambiguous = rec.is_ambiguous or item.is_ambiguous
        rec.is_jurisdiction_dependent = (
            rec.is_jurisdiction_dependent or item.is_jurisdiction_dependent
        )
        if item.ambiguity_note:
            rec.ambiguity_note = item.ambiguity_note

    if doc_summary is not None:
        doc.summary_json = {
            "executive_summary": doc_summary.executive_summary,
            "overall_risk_level": doc_summary.overall_risk_level.value,
            "key_risks": doc_summary.key_risks,
        }
        doc.extracted_fields_json = doc_summary.extracted_fields.model_dump()

    db.add(
        AuditLog(
            user_id=doc.user_id,
            action="document.clauses_analyzed",
            resource_type="document",
            resource_id=str(doc.id),
            metadata_json={
                "clause_count": len(clause_records),
                "llm_used": llm_used,
                "pii_redaction": doc.pii_redaction_enabled,
            },
        )
    )
    db.commit()
    return len(clause_records), llm_used
