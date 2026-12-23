from __future__ import annotations

import logging
import threading

from app.core.config import get_settings
from app.workers.tasks import (
    analyze_document_task,
    extract_deadlines_task,
    ingest_document_task,
)

logger = logging.getLogger(__name__)


def _run_in_background(fn, *args) -> None:
    def _wrapper() -> None:
        try:
            fn(*args)
        except Exception:
            logger.exception("Inline background task failed: %s(%s)", fn.__name__, args)

    thread = threading.Thread(target=_wrapper, daemon=True)
    thread.start()


def dispatch_ingest(document_id: str) -> None:
    settings = get_settings()
    if settings.task_runner == "inline" or settings.dev_local_mode:
        _run_in_background(ingest_document_task.run, document_id)
    else:
        ingest_document_task.delay(document_id)


def dispatch_analyze(document_id: str) -> None:
    settings = get_settings()
    if settings.task_runner == "inline" or settings.dev_local_mode:
        _run_in_background(analyze_document_task.run, document_id)
    else:
        analyze_document_task.delay(document_id)


def dispatch_extract_deadlines(document_id: str) -> None:
    settings = get_settings()
    if settings.task_runner == "inline" or settings.dev_local_mode:
        _run_in_background(extract_deadlines_task.run, document_id)
    else:
        extract_deadlines_task.delay(document_id)
