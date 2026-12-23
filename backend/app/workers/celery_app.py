from __future__ import annotations

import logging
from typing import Any, Callable

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class _InlineTask:
    """Lightweight decorator shim when Celery isn't installed (e.g. Vercel slim deploy)."""

    def __init__(self, fn: Callable[..., Any], bind: bool = False) -> None:
        self._fn = fn
        self._bind = bind

    def run(self, *args: Any, **kwargs: Any) -> Any:
        if self._bind:
            return self._fn(self, *args, **kwargs)
        return self._fn(*args, **kwargs)

    def delay(self, *args: Any, **kwargs: Any) -> Any:
        return self.run(*args, **kwargs)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.run(*args, **kwargs)


class _DummyCelery:
    def task(self, *targs: Any, bind: bool = False, **tkwargs: Any):
        def decorator(fn: Callable[..., Any]) -> _InlineTask:
            return _InlineTask(fn, bind=bind)

        return decorator


try:
    from celery import Celery
    from celery.schedules import crontab

    celery_app: Any = Celery(
        "legalease",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=["app.workers.tasks"],
    )
    celery_app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        beat_schedule={
            "send-due-reminders-hourly": {
                "task": "app.workers.tasks.send_due_reminders_task",
                "schedule": crontab(minute=0),
            },
        },
    )
except ImportError:
    logger.info("Celery not installed; using inline synchronous task shim.")
    celery_app = _DummyCelery()
