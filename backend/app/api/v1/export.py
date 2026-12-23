from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import Clause, Deadline, Document, User
from app.db.session import get_db
from app.services.pdf_export import render_document_summary_pdf

router = APIRouter(prefix="/documents", tags=["Export"])


@router.get("/{document_id}/export/pdf")
async def export_document_summary_pdf(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    doc = (
        await db.execute(
            select(Document).where(Document.id == document_id, Document.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    clauses = (
        await db.execute(
            select(Clause)
            .where(Clause.document_id == doc.id)
            .order_by(Clause.order_index.asc())
        )
    ).scalars().all()
    deadlines = (
        await db.execute(
            select(Deadline)
            .where(Deadline.document_id == doc.id)
            .order_by(Deadline.due_date.asc().nulls_last())
        )
    ).scalars().all()

    pdf_bytes = render_document_summary_pdf(doc, list(clauses), list(deadlines))
    safe_stem = doc.filename.rsplit(".", 1)[0]
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_stem}-summary.pdf"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
