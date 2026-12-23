from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select

from app.db.models import AuditLog, Deadline, Document, DocumentPage, DocumentStatus, User
from app.db.session import SyncSessionLocal
from app.services.clauses.pipeline import run_clause_pipeline_sync
from app.services.deadlines.emailer import send_reminder_email
from app.services.deadlines.pipeline import extract_and_save_deadlines_sync
from app.services.parsing.pipeline import parse_document_bytes
from app.services.retrieval.indexer import index_document_chunks_sync
from app.services.storage import get_storage_service
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _finalize_status_message(
    doc: Document,
    clause_count: int,
    llm_used: bool,
    chunk_count: int = 0,
    embedded: bool = False,
    deadline_count: int = 0,
) -> str:
    parts: list[str] = []
    if doc.low_confidence_pages:
        pages_str = ", ".join(str(p) for p in doc.low_confidence_pages)
        parts.append(f"Low OCR confidence on page(s): {pages_str}")
    elif doc.is_scanned and doc.ocr_confidence is not None:
        parts.append(f"OCR {doc.ocr_confidence:.1f}% via {doc.ocr_provider_used}")
    else:
        parts.append("Digital text extracted")

    if clause_count > 0:
        parts.append(
            f"{clause_count} clauses analyzed"
            if llm_used
            else f"{clause_count} clauses segmented"
        )
    if chunk_count > 0:
        parts.append(
            f"{chunk_count} chunks indexed (hybrid)"
            if embedded
            else f"{chunk_count} chunks indexed (FTS)"
        )
    if deadline_count > 0:
        parts.append(f"{deadline_count} deadline(s)")
    return "Ready (" + " · ".join(parts) + ")"


@celery_app.task(
    bind=True,
    name="app.workers.tasks.ingest_document_task",
    max_retries=2,
    default_retry_delay=15,
)
def ingest_document_task(self, document_id: str) -> dict[str, object]:
    """Decrypt uploaded document, parse/OCR, analyze clauses, index chunks, and extract deadlines."""
    doc_uuid = UUID(document_id)
    storage = get_storage_service()

    with SyncSessionLocal() as db:
        doc = db.get(Document, doc_uuid)
        if doc is None:
            logger.warning("ingest_document_task: document %s no longer exists", document_id)
            return {"status": "missing", "document_id": document_id}

        try:
            doc.status = DocumentStatus.PARSING
            doc.status_message = "Decrypting and extracting text (OCR runs automatically for scans)"
            doc.error_detail = None
            db.commit()

            raw_bytes = storage.get_decrypted(doc.storage_key, doc.encrypted_dek)

            parsed = parse_document_bytes(
                raw_bytes,
                file_ext=doc.file_ext,
                title=doc.filename,
                language=doc.language,
            )

            if parsed.rendered_pdf_bytes:
                if doc.rendered_pdf_key:
                    storage.delete_object(doc.rendered_pdf_key)
                preview_key = f"users/{doc.user_id}/documents/{doc.id}/viewer.pdf"
                preview_dek = storage.put_encrypted(
                    preview_key,
                    parsed.rendered_pdf_bytes,
                    content_type="application/pdf",
                )
                doc.rendered_pdf_key = preview_key
                doc.rendered_pdf_dek = preview_dek

            db.execute(delete(DocumentPage).where(DocumentPage.document_id == doc.id))
            for page in parsed.pages:
                db.add(
                    DocumentPage(
                        document_id=doc.id,
                        page_number=page.page_number,
                        width=page.width,
                        height=page.height,
                        text=page.text,
                        is_ocr=page.is_ocr,
                        ocr_confidence=page.ocr_confidence,
                        is_low_confidence=page.is_low_confidence,
                        spans_json=page.spans,
                    )
                )

            doc.is_scanned = parsed.is_scanned
            doc.ocr_provider_used = parsed.ocr_provider_used
            doc.ocr_confidence = parsed.ocr_confidence
            doc.low_confidence_pages = parsed.low_confidence_pages
            doc.page_count = len(parsed.pages)
            doc.status = DocumentStatus.ANALYZING
            doc.status_message = "Segmenting clauses, resolving cross-references, and simplifying"
            db.commit()

            clause_count, llm_used = run_clause_pipeline_sync(db, doc)

            doc.status = DocumentStatus.INDEXING
            doc.status_message = "Indexing chunks and extracting obligations & deadlines"
            db.commit()

            chunk_count, embedded = index_document_chunks_sync(db, doc)
            deadline_count = extract_and_save_deadlines_sync(db, doc)

            doc.status = DocumentStatus.READY
            doc.status_message = _finalize_status_message(
                doc, clause_count, llm_used, chunk_count, embedded, deadline_count
            )
            doc.processed_at = datetime.now(UTC)

            db.add(
                AuditLog(
                    user_id=doc.user_id,
                    action="document.ingested",
                    resource_type="document",
                    resource_id=str(doc.id),
                    metadata_json={
                        "page_count": doc.page_count,
                        "is_scanned": doc.is_scanned,
                        "ocr_provider": doc.ocr_provider_used,
                        "ocr_confidence": doc.ocr_confidence,
                        "low_confidence_pages": doc.low_confidence_pages,
                        "clause_count": clause_count,
                        "llm_used": llm_used,
                        "chunk_count": chunk_count,
                        "embedded": embedded,
                        "deadline_count": deadline_count,
                    },
                )
            )
            db.commit()

            return {
                "status": "ready",
                "document_id": document_id,
                "page_count": doc.page_count,
                "clause_count": clause_count,
                "llm_used": llm_used,
                "chunk_count": chunk_count,
                "embedded": embedded,
                "deadline_count": deadline_count,
            }

        except Exception as exc:
            logger.exception("Ingestion failed for document %s", document_id)
            db.rollback()
            doc = db.get(Document, doc_uuid)
            if doc is not None:
                doc.status = DocumentStatus.FAILED
                doc.status_message = "Processing failed"
                doc.error_detail = str(exc)[:2000]
                db.add(
                    AuditLog(
                        user_id=doc.user_id,
                        action="document.ingestion_failed",
                        resource_type="document",
                        resource_id=str(doc.id),
                        metadata_json={"error": str(exc)[:500]},
                    )
                )
                db.commit()
            raise


@celery_app.task(
    bind=True,
    name="app.workers.tasks.analyze_document_task",
    max_retries=1,
    default_retry_delay=10,
)
def analyze_document_task(self, document_id: str) -> dict[str, object]:
    """Re-run clause analysis, hybrid search indexing, and deadline extraction."""
    doc_uuid = UUID(document_id)
    with SyncSessionLocal() as db:
        doc = db.get(Document, doc_uuid)
        if doc is None:
            return {"status": "missing", "document_id": document_id}
        try:
            clause_count, llm_used = run_clause_pipeline_sync(db, doc)
            doc.status = DocumentStatus.INDEXING
            doc.status_message = "Re-indexing chunks and updating deadlines"
            db.commit()
            chunk_count, embedded = index_document_chunks_sync(db, doc)
            deadline_count = extract_and_save_deadlines_sync(db, doc)
            doc.status = DocumentStatus.READY
            doc.status_message = _finalize_status_message(
                doc, clause_count, llm_used, chunk_count, embedded, deadline_count
            )
            doc.processed_at = datetime.now(UTC)
            db.commit()
            return {
                "status": "ready",
                "clause_count": clause_count,
                "llm_used": llm_used,
                "chunk_count": chunk_count,
                "embedded": embedded,
                "deadline_count": deadline_count,
            }
        except Exception as exc:
            logger.exception("Clause analysis task failed for %s", document_id)
            db.rollback()
            doc = db.get(Document, doc_uuid)
            if doc is not None:
                doc.status = DocumentStatus.FAILED
                doc.status_message = "Clause analysis failed"
                doc.error_detail = str(exc)[:2000]
                db.commit()
            raise


@celery_app.task(name="app.workers.tasks.extract_deadlines_task")
def extract_deadlines_task(document_id: str) -> dict[str, object]:
    doc_uuid = UUID(document_id)
    with SyncSessionLocal() as db:
        doc = db.get(Document, doc_uuid)
        if doc is None:
            return {"status": "missing"}
        count = extract_and_save_deadlines_sync(db, doc)
        return {"status": "ok", "deadline_count": count}


@celery_app.task(name="app.workers.tasks.send_due_reminders_task")
def send_due_reminders_task() -> dict[str, int]:
    """Hourly Celery Beat task sending SMTP/Mailpit reminders for upcoming deadlines."""
    today = date.today()
    checked = 0
    sent = 0

    with SyncSessionLocal() as db:
        rows = db.execute(
            select(Deadline, User, Document.filename)
            .join(User, Deadline.user_id == User.id)
            .join(Document, Deadline.document_id == Document.id)
            .where(
                Deadline.is_completed.is_(False),
                Deadline.reminder_enabled.is_(True),
                Deadline.reminder_sent_at.is_(None),
                Deadline.due_date.is_not(None),
                User.email_notifications.is_(True),
                User.is_active.is_(True),
            )
        ).all()

        for dl, user, doc_name in rows:
            checked += 1
            if dl.due_date is None:
                continue
            window_end = today + timedelta(days=user.reminder_days_before)
            if today <= dl.due_date <= window_end:
                try:
                    send_reminder_email(
                        to_email=user.email,
                        user_name=user.full_name,
                        document_name=doc_name,
                        deadline_title=dl.title,
                        due_date_str=dl.due_date.isoformat(),
                        calculation_note=dl.calculation_explanation,
                        source_quote=dl.source_quote,
                    )
                    dl.reminder_sent_at = datetime.now(UTC)
                    db.add(
                        AuditLog(
                            user_id=user.id,
                            action="reminder.email_sent",
                            resource_type="deadline",
                            resource_id=str(dl.id),
                            metadata_json={"due_date": dl.due_date.isoformat(), "to": user.email},
                        )
                    )
                    sent += 1
                except Exception as exc:
                    logger.warning("Failed sending reminder for deadline %s: %s", dl.id, exc)

        db.commit()

    return {"checked": checked, "sent": sent}
