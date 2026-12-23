from __future__ import annotations

import asyncio
import hmac

from fastapi import APIRouter, Header, HTTPException, status

from app.core.config import get_settings
from app.workers.tasks import send_due_reminders_task

router = APIRouter(prefix="/cron", tags=["Cron"])


@router.get("/reminders")
async def trigger_due_reminders(
    authorization: str | None = Header(default=None),
) -> dict[str, int]:
    """Serverless trigger for due deadline reminder emails (replaces Celery Beat on Vercel).

    Protected by CRON_SECRET as a Bearer token.
    """
    settings = get_settings()
    if not settings.cron_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CRON_SECRET is not configured on this server.",
        )

    expected = f"Bearer {settings.cron_secret}"
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid cron authorization token.",
        )

    return await asyncio.to_thread(send_due_reminders_task.run)
