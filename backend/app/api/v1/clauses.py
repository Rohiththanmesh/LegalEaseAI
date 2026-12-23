from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import Clause, ClauseTag, Document, DocumentStatus, RiskLevel, User
from app.db.session import get_db
from app.schemas.phase2 import AnalyzeTriggerResponse, ClauseOut
from app.workers.dispatcher import dispatch_analyze_async, should_run_sync

router = APIRouter(prefix="/documents", tags=["Clauses"])


async def _ensure_owned_document(document_id: UUID, user_id: UUID, db: AsyncSession) -> Document:
    result = await db.execute(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    doc = result.scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return doc


@router.get("/{document_id}/clauses", response_model=list[ClauseOut])
async def list_clauses(
    document_id: UUID,
    tag: ClauseTag | None = Query(default=None),
    risk_level: RiskLevel | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ClauseOut]:
    await _ensure_owned_document(document_id, current_user.id, db)

    stmt = select(Clause).where(Clause.document_id == document_id)
    if tag is not None:
        stmt = stmt.where(Clause.tag == tag)
    if risk_level is not None:
        stmt = stmt.where(Clause.risk_level == risk_level)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Clause.heading.ilike(like),
                Clause.clause_number.ilike(like),
                Clause.original_text.ilike(like),
                Clause.simple_explanation.ilike(like),
            )
        )

    stmt = stmt.order_by(Clause.order_index.asc())
    result = await db.execute(stmt)
    return [ClauseOut.model_validate(cl) for cl in result.scalars().all()]


@router.get("/{document_id}/clauses/{clause_id}", response_model=ClauseOut)
async def get_clause(
    document_id: UUID,
    clause_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ClauseOut:
    await _ensure_owned_document(document_id, current_user.id, db)

    result = await db.execute(
        select(Clause).where(Clause.id == clause_id, Clause.document_id == document_id)
    )
    clause = result.scalar_one_or_none()
    if clause is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Clause not found.",
        )
    return ClauseOut.model_validate(clause)


@router.post("/{document_id}/analyze", response_model=AnalyzeTriggerResponse)
async def trigger_clause_analysis(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AnalyzeTriggerResponse:
    doc = await _ensure_owned_document(document_id, current_user.id, db)
    if doc.page_count == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document has no extracted pages yet. Wait for parsing/OCR to finish.",
        )

    doc.status = DocumentStatus.ANALYZING
    doc.status_message = "Re-running clause segmentation and plain-language analysis"
    await db.commit()

    task_result = await dispatch_analyze_async(str(doc.id))
    await db.refresh(doc)
    if should_run_sync():
        clause_count = int(task_result.get("clause_count", 0)) if isinstance(task_result, dict) else 0
        llm_used = bool(task_result.get("llm_used", False)) if isinstance(task_result, dict) else False
        return AnalyzeTriggerResponse(
            document_id=doc.id,
            status=doc.status.value,
            clause_count=clause_count,
            llm_analyzed=llm_used,
            message=doc.status_message or "Clause analysis completed.",
        )
    return AnalyzeTriggerResponse(
        document_id=doc.id,
        status=doc.status.value,
        clause_count=0,
        llm_analyzed=False,
        message="Clause analysis queued.",
    )
