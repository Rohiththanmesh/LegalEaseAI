from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import AuditLog, Document, User
from app.db.session import get_db
from app.schemas.phase1 import SettingsUpdateRequest, UserOut
from app.services.storage import get_storage_service

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("", response_model=UserOut)
async def get_settings_profile(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)


@router.patch("", response_model=UserOut)
async def update_settings_profile(
    payload: SettingsUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.pii_redaction_default is not None:
        current_user.pii_redaction_default = payload.pii_redaction_default
    if payload.email_notifications is not None:
        current_user.email_notifications = payload.email_notifications
    if payload.reminder_days_before is not None:
        current_user.reminder_days_before = payload.reminder_days_before

    db.add(
        AuditLog(
            user_id=current_user.id,
            action="settings.updated",
            resource_type="user",
            resource_id=str(current_user.id),
        )
    )
    await db.commit()
    await db.refresh(current_user)
    return UserOut.model_validate(current_user)


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Permanently delete the user account, encrypted S3 objects, and all derived data."""
    storage = get_storage_service()
    result = await db.execute(select(Document).where(Document.user_id == current_user.id))
    for doc in result.scalars().all():
        storage.delete_object(doc.storage_key)
        if doc.rendered_pdf_key:
            storage.delete_object(doc.rendered_pdf_key)

    db.add(
        AuditLog(
            user_id=None,
            action="account.deleted",
            resource_type="user",
            resource_id=str(current_user.id),
        )
    )
    await db.delete(current_user)
    await db.commit()
