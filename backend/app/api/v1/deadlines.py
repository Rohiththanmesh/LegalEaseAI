from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import Deadline, Document, ObligationType, User
from app.db.session import get_db
from app.schemas.phase4 import DeadlineCreateRequest, DeadlineOut, DeadlineUpdateRequest
from app.services.deadlines.calculator import compute_relative_date
from app.services.deadlines.ics import generate_ics_bytes
from app.workers.dispatcher import dispatch_extract_deadlines_async, should_run_sync

router = APIRouter(prefix="/deadlines", tags=["Deadlines & Reminders"])


def _to_out(dl: Deadline, doc_name: str | None) -> DeadlineOut:
    data = DeadlineOut.model_validate(dl)
    data.document_name = doc_name
    return data


@router.get("", response_model=list[DeadlineOut])
async def list_deadlines(
    document_id: UUID | None = Query(default=None),
    obligation_type: ObligationType | None = Query(default=None),
    upcoming_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DeadlineOut]:
    stmt = (
        select(Deadline, Document.filename)
        .join(Document, Deadline.document_id == Document.id)
        .where(Deadline.user_id == current_user.id)
    )
    if document_id is not None:
        stmt = stmt.where(Deadline.document_id == document_id)
    if obligation_type is not None:
        stmt = stmt.where(Deadline.obligation_type == obligation_type)
    if upcoming_only:
        stmt = stmt.where(
            Deadline.is_completed.is_(False),
            Deadline.due_date.is_not(None),
            Deadline.due_date >= date.today(),
        )
    stmt = stmt.order_by(Deadline.due_date.asc().nulls_last(), Deadline.created_at.desc())
    rows = (await db.execute(stmt)).all()
    return [_to_out(dl, fname) for dl, fname in rows]


@router.post("", response_model=DeadlineOut, status_code=status.HTTP_201_CREATED)
async def create_deadline(
    payload: DeadlineCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DeadlineOut:
    doc = (
        await db.execute(
            select(Document).where(
                Document.id == payload.document_id,
                Document.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    due = payload.due_date
    calc_note: str | None = None
    if due is None and payload.relative_expression:
        res = compute_relative_date(
            payload.relative_expression,
            anchor_date=payload.anchor_date,
            anchor_label=payload.anchor_event,
        )
        due = res.due_date
        calc_note = res.calculation_explanation

    dl = Deadline(
        document_id=doc.id,
        user_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        obligation_type=payload.obligation_type,
        due_date=due,
        relative_expression=payload.relative_expression,
        anchor_event=payload.anchor_event,
        calculation_explanation=calc_note,
        recurrence_rule=payload.recurrence_rule,
        obligated_party=payload.obligated_party,
        source_page=payload.source_page,
        reminder_enabled=payload.reminder_enabled,
    )
    db.add(dl)
    await db.commit()
    await db.refresh(dl)
    return _to_out(dl, doc.filename)


@router.patch("/{deadline_id}", response_model=DeadlineOut)
async def update_deadline(
    deadline_id: UUID,
    payload: DeadlineUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DeadlineOut:
    row = (
        await db.execute(
            select(Deadline, Document.filename)
            .join(Document, Deadline.document_id == Document.id)
            .where(Deadline.id == deadline_id, Deadline.user_id == current_user.id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deadline not found.")
    dl, fname = row

    if payload.title is not None:
        dl.title = payload.title.strip()
    if payload.is_completed is not None:
        dl.is_completed = payload.is_completed
    if payload.reminder_enabled is not None:
        dl.reminder_enabled = payload.reminder_enabled
    if payload.anchor_event is not None:
        dl.anchor_event = payload.anchor_event
    if payload.relative_expression is not None:
        dl.relative_expression = payload.relative_expression

    if payload.due_date is not None:
        dl.due_date = payload.due_date
        dl.reminder_sent_at = None
    elif payload.anchor_date is not None and dl.relative_expression:
        res = compute_relative_date(
            dl.relative_expression,
            anchor_date=payload.anchor_date,
            anchor_label=dl.anchor_event or "Anchor Date",
        )
        dl.due_date = res.due_date
        dl.calculation_explanation = res.calculation_explanation
        dl.reminder_sent_at = None

    await db.commit()
    await db.refresh(dl)
    return _to_out(dl, fname)


@router.delete("/{deadline_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_deadline(
    deadline_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    dl = (
        await db.execute(
            select(Deadline).where(Deadline.id == deadline_id, Deadline.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if dl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deadline not found.")
    await db.delete(dl)
    await db.commit()


@router.get("/export/ics")
async def export_deadlines_ics(
    document_id: UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    stmt = select(Deadline).where(
        Deadline.user_id == current_user.id,
        Deadline.due_date.is_not(None),
    )
    if document_id is not None:
        stmt = stmt.where(Deadline.document_id == document_id)
    deadlines = (await db.execute(stmt.order_by(Deadline.due_date.asc()))).scalars().all()

    ics_bytes = generate_ics_bytes(
        deadlines,
        reminder_days_before=current_user.reminder_days_before,
        calendar_name="LegalEaseAI Contract Deadlines",
    )
    return Response(
        content=ics_bytes,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="legalease-deadlines.ics"',
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/extract/{document_id}")
async def trigger_deadline_extraction(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    doc = (
        await db.execute(
            select(Document).where(Document.id == document_id, Document.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    task_result = await dispatch_extract_deadlines_async(str(doc.id))
    if should_run_sync():
        count = int(task_result.get("deadline_count", 0)) if isinstance(task_result, dict) else 0
        return {"status": "completed", "document_id": str(doc.id), "deadline_count": str(count)}
    return {"status": "queued", "document_id": str(doc.id)}
