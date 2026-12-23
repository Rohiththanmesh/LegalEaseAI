from __future__ import annotations

import logging
import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core.security import sha256_hex
from app.db.models import AuditLog, Document, DocumentStatus, User
from app.db.session import get_db
from app.schemas.phase1 import (
    DocumentDetailOut,
    DocumentOut,
    DocumentStatusOut,
    MultiUploadResponse,
    SignedUrlResponse,
    UploadResultItem,
)
from app.services.malware import get_malware_scanner
from app.services.storage import get_storage_service, verify_file_signature
from app.services.validation import validate_upload
from app.workers.dispatcher import dispatch_ingest_async

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["Documents"])


async def _get_owned_document(
    document_id: UUID,
    user_id: UUID,
    db: AsyncSession,
    with_pages: bool = False,
) -> Document:
    stmt = select(Document).where(Document.id == document_id, Document.user_id == user_id)
    if with_pages:
        stmt = stmt.options(selectinload(Document.pages))
    result = await db.execute(stmt)
    doc = result.scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return doc


@router.post("/upload", response_model=MultiUploadResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(get_settings().rate_limit_upload)
async def upload_documents(
    request: Request,
    files: list[UploadFile] = File(...),
    pii_redaction_enabled: bool | None = Form(default=None),
    language: str = Form(default="eng"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MultiUploadResponse:
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one file is required.",
        )

    settings = get_settings()
    storage = get_storage_service()
    scanner = get_malware_scanner()
    use_pii_redaction = (
        current_user.pii_redaction_default
        if pii_redaction_enabled is None
        else pii_redaction_enabled
    )

    results: list[UploadResultItem] = []

    for upload in files:
        raw_name = upload.filename or "document"
        try:
            content = await upload.read(settings.max_upload_size_bytes + 1)
            safe_name, ext, canonical_mime = validate_upload(raw_name, content)

            scan = scanner.scan_bytes(content, safe_name)
            if not scan.clean:
                db.add(
                    AuditLog(
                        user_id=current_user.id,
                        action="document.upload_blocked_malware",
                        resource_type="document",
                        metadata_json={"filename": safe_name, "scanner": scan.scanner, "detail": scan.detail},
                    )
                )
                await db.commit()
                results.append(
                    UploadResultItem(
                        filename=raw_name,
                        success=False,
                        error=f"File blocked by security scan ({scan.signature or scan.detail}).",
                    )
                )
                continue

            doc_id = uuid.uuid4()
            storage_key = f"users/{current_user.id}/documents/{doc_id}/original{ext}"
            wrapped_dek = storage.put_encrypted(storage_key, content, content_type=canonical_mime)

            doc = Document(
                id=doc_id,
                user_id=current_user.id,
                filename=safe_name,
                original_filename=raw_name[:255],
                mime_type=canonical_mime,
                file_ext=ext,
                file_size_bytes=len(content),
                sha256_hash=sha256_hex(content),
                storage_key=storage_key,
                encrypted_dek=wrapped_dek,
                status=DocumentStatus.PENDING,
                status_message="Queued for parsing and OCR",
                language=language[:16] or "eng",
                pii_redaction_enabled=use_pii_redaction,
            )
            db.add(doc)
            await db.flush()

            db.add(
                AuditLog(
                    user_id=current_user.id,
                    action="document.uploaded",
                    resource_type="document",
                    resource_id=str(doc.id),
                    metadata_json={
                        "filename": safe_name,
                        "size_bytes": len(content),
                        "mime_type": canonical_mime,
                        "malware_scanner": scan.scanner,
                    },
                )
            )
            await db.commit()
            await dispatch_ingest_async(str(doc.id))
            await db.refresh(doc)
            results.append(
                UploadResultItem(
                    document=DocumentOut.model_validate(doc),
                    filename=safe_name,
                    success=True,
                )
            )
        except HTTPException as exc:
            results.append(
                UploadResultItem(filename=raw_name, success=False, error=str(exc.detail))
            )
        except Exception as exc:
            logger.exception("Upload failed for %s", raw_name)
            await db.rollback()
            results.append(
                UploadResultItem(
                    filename=raw_name,
                    success=False,
                    error=f"Upload failed: {exc}",
                )
            )

    return MultiUploadResponse(results=results)


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentOut]:
    result = await db.execute(
        select(Document)
        .where(Document.user_id == current_user.id)
        .order_by(Document.created_at.desc())
    )
    return [DocumentOut.model_validate(doc) for doc in result.scalars().all()]


@router.get("/{document_id}", response_model=DocumentDetailOut)
async def get_document(
    document_id: UUID,
    include_spans: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentDetailOut:
    doc = await _get_owned_document(document_id, current_user.id, db, with_pages=True)
    detail = DocumentDetailOut.model_validate(doc)
    if not include_spans:
        for page in detail.pages:
            page.spans_json = []
    return detail


@router.get("/{document_id}/status", response_model=DocumentStatusOut)
async def get_document_status(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentStatusOut:
    doc = await _get_owned_document(document_id, current_user.id, db)
    return DocumentStatusOut.model_validate(doc)


@router.get("/{document_id}/signed-url", response_model=SignedUrlResponse)
async def get_document_signed_url(
    document_id: UUID,
    variant: str = Query(default="viewer", pattern="^(viewer|original)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SignedUrlResponse:
    doc = await _get_owned_document(document_id, current_user.id, db)
    storage = get_storage_service()
    signed = storage.sign_document_access_url(doc.id, current_user.id, variant=variant)
    return SignedUrlResponse(
        url=signed["path"],
        expires_at=signed["expires_at"],
        ttl_seconds=signed["ttl_seconds"],
        variant=variant,
    )


@router.get("/{document_id}/file")
async def stream_document_file(
    document_id: UUID,
    variant: str = Query(default="viewer", pattern="^(viewer|original)$"),
    expires: int = Query(...),
    uid: UUID = Query(...),
    sig: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> Response:
    if not verify_file_signature(str(document_id), str(uid), variant, expires, sig):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Signed file URL is invalid or expired.",
        )

    doc = await _get_owned_document(document_id, uid, db)
    storage = get_storage_service()

    if variant == "viewer" and doc.rendered_pdf_key and doc.rendered_pdf_dek:
        data = storage.get_decrypted(doc.rendered_pdf_key, doc.rendered_pdf_dek)
        media_type = "application/pdf"
        disposition_name = f"{doc.filename}.pdf" if not doc.filename.lower().endswith(".pdf") else doc.filename
    else:
        data = storage.get_decrypted(doc.storage_key, doc.encrypted_dek)
        media_type = doc.mime_type
        disposition_name = doc.filename

    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="{disposition_name}"',
            "Cache-Control": "private, no-store, max-age=0",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{document_id}/reprocess", response_model=DocumentStatusOut)
async def reprocess_document(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentStatusOut:
    doc = await _get_owned_document(document_id, current_user.id, db)
    doc.status = DocumentStatus.PENDING
    doc.status_message = "Re-queued for processing"
    doc.error_detail = None
    await db.commit()
    await dispatch_ingest_async(str(doc.id))
    await db.refresh(doc)
    return DocumentStatusOut.model_validate(doc)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    doc = await _get_owned_document(document_id, current_user.id, db)
    storage = get_storage_service()
    storage.delete_object(doc.storage_key)
    if doc.rendered_pdf_key:
        storage.delete_object(doc.rendered_pdf_key)

    db.add(
        AuditLog(
            user_id=current_user.id,
            action="document.deleted",
            resource_type="document",
            resource_id=str(doc.id),
            metadata_json={"filename": doc.filename},
        )
    )
    await db.delete(doc)
    await db.commit()
