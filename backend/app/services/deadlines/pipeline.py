from __future__ import annotations

import asyncio
import logging

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Clause, Deadline, Document
from app.services.deadlines.extractor import extract_deadlines_from_clauses

logger = logging.getLogger(__name__)


def extract_and_save_deadlines_sync(db: Session, doc: Document) -> int:
    """Extract deadlines/obligations for a document and replace existing extracted rows."""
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
        return 0

    payload = [
        {
            "id": str(c.id),
            "heading": c.heading,
            "original_text": c.original_text,
            "page_start": c.page_start,
        }
        for c in clauses
    ]

    extracted = asyncio.run(
        extract_deadlines_from_clauses(
            clauses=payload,
            extracted_fields=doc.extracted_fields_json,
            pii_redaction_enabled=doc.pii_redaction_enabled,
        )
    )

    db.execute(delete(Deadline).where(Deadline.document_id == doc.id))
    for item in extracted:
        db.add(
            Deadline(
                document_id=doc.id,
                user_id=doc.user_id,
                title=item["title"],
                description=item["description"],
                obligation_type=item["obligation_type"],
                due_date=item["due_date"],
                relative_expression=item["relative_expression"],
                anchor_event=item["anchor_event"],
                calculation_explanation=item["calculation_explanation"],
                recurrence_rule=item["recurrence_rule"],
                obligated_party=item["obligated_party"],
                source_quote=item["source_quote"],
                source_page=item["source_page"],
                reminder_enabled=True,
            )
        )
    db.commit()
    return len(extracted)
