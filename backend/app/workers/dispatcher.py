from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any

from app.core.config import get_settings
from app.workers.tasks import (
    analyze_document_task,
    extract_deadlines_task,
    ingest_document_task,
)

logger = logging.getLogger(__name__)


def should_run_sync() -> bool:
    return get_settings().effective_task_runner == "sync"


def _run_safely(fn, *args) -> Any:
    try:
        return fn(*args)
    except Exception:
        logger.exception("Task execution failed: %s(%s)", fn.__name__, args)
        return None


def _run_in_background(fn, *args) -> None:
    thread = threading.Thread(target=_run_safely, args=(fn, *args), daemon=True)
    thread.start()


def _run_sync_in_thread(fn, *args) -> Any:
    """Run sync task in a dedicated thread so internal asyncio.run() calls work safely."""
    result: dict[str, Any] = {"value": None}

    def _target() -> None:
        result["value"] = _run_safely(fn, *args)

    thread = threading.Thread(target=_target, daemon=False)
    thread.start()
    thread.join()
    return result["value"]


def dispatch_ingest(document_id: str) -> Any:
    runner = get_settings().effective_task_runner
    if runner == "sync":
        return _run_sync_in_thread(ingest_document_task.run, document_id)
    if runner == "inline":
        _run_in_background(ingest_document_task.run, document_id)
        return None
    ingest_document_task.delay(document_id)
    return None


def dispatch_analyze(document_id: str) -> Any:
    runner = get_settings().effective_task_runner
    if runner == "sync":
        return _run_sync_in_thread(analyze_document_task.run, document_id)
    if runner == "inline":
        _run_in_background(analyze_document_task.run, document_id)
        return None
    analyze_document_task.delay(document_id)
    return None


def dispatch_extract_deadlines(document_id: str) -> Any:
    runner = get_settings().effective_task_runner
    if runner == "sync":
        return _run_sync_in_thread(extract_deadlines_task.run, document_id)
    if runner == "inline":
        _run_in_background(extract_deadlines_task.run, document_id)
        return None
    extract_deadlines_task.delay(document_id)
    return None


async def dispatch_ingest_async(document_id: str) -> Any:
    """Async-safe dispatcher: awaits completion in a thread when running in sync (serverless) mode."""
    runner = get_settings().effective_task_runner
    if runner == "sync":
        return await asyncio.to_thread(_run_safely, ingest_document_task.run, document_id)
    if runner == "inline":
        _run_in_background(ingest_document_task.run, document_id)
        return None
    ingest_document_task.delay(document_id)
    return None


async def dispatch_analyze_async(document_id: str) -> Any:
    runner = get_settings().effective_task_runner
    if runner == "sync":
        return await asyncio.to_thread(_run_safely, analyze_document_task.run, document_id)
    if runner == "inline":
        _run_in_background(analyze_document_task.run, document_id)
        return None
    analyze_document_task.delay(document_id)
    return None


async def dispatch_extract_deadlines_async(document_id: str) -> Any:
    runner = get_settings().effective_task_runner
    if runner == "sync":
        return await asyncio.to_thread(_run_safely, extract_deadlines_task.run, document_id)
    if runner == "inline":
        _run_in_background(extract_deadlines_task.run, document_id)
        return None
    extract_deadlines_task.delay(document_id)
    return None
