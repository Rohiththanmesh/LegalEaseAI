from __future__ import annotations

import os
import re
from pathlib import Path

from fastapi import HTTPException, status

from app.core.config import get_settings

try:
    import magic  # type: ignore[import-untyped]
except Exception:  # pragma: no cover - optional fallback if libmagic missing
    magic = None  # type: ignore[assignment]

ALLOWED_MIME_BY_EXT: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "text/csv", "application/octet-stream"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".tif": {"image/tiff"},
    ".tiff": {"image/tiff"},
}

CANONICAL_MIME_BY_EXT: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}

MAGIC_HEADERS: dict[str, tuple[bytes, ...]] = {
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".tif": (b"II*\x00", b"MM\x00*"),
    ".tiff": (b"II*\x00", b"MM\x00*"),
    ".docx": (b"PK\x03\x04",),
}

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def sanitize_filename(filename: str) -> str:
    """Remove path traversal, control chars, and unsafe symbols from filename."""
    base = os.path.basename(filename or "document").replace("\x00", "")
    cleaned = _SAFE_NAME_RE.sub("_", base).strip(" ._")
    if not cleaned:
        cleaned = "document"
    if len(cleaned) > 200:
        stem = Path(cleaned).stem[:170]
        suffix = Path(cleaned).suffix[:20]
        cleaned = f"{stem}{suffix}"
    return cleaned


def detect_mime(content: bytes, ext: str) -> str:
    if magic is not None:
        try:
            detected = magic.from_buffer(content[:8192], mime=True)
            if detected:
                return detected.lower()
        except Exception:
            pass
    return CANONICAL_MIME_BY_EXT.get(ext, "application/octet-stream")


def _matches_magic_header(content: bytes, ext: str) -> bool:
    signatures = MAGIC_HEADERS.get(ext)
    if not signatures:
        # TXT has no binary magic header; reject files with excessive NUL bytes
        return b"\x00" not in content[:4096]
    return any(content.startswith(sig) for sig in signatures)


def validate_upload(filename: str, content: bytes) -> tuple[str, str, str]:
    """Validate uploaded file extension, size, magic header, and MIME type.

    Returns (sanitized_filename, extension, canonical_mime_type).
    """
    settings = get_settings()
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()

    if ext not in settings.allowed_extensions_set:
        allowed = ", ".join(sorted(settings.allowed_extensions_set))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed types: {allowed}",
        )

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(content) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the {settings.max_upload_size_mb} MB limit.",
        )

    if not _matches_magic_header(content, ext):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File contents do not match the declared '{ext}' format.",
        )

    detected_mime = detect_mime(content, ext)
    allowed_mimes = ALLOWED_MIME_BY_EXT.get(ext, set())
    if allowed_mimes and detected_mime not in allowed_mimes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Detected MIME type '{detected_mime}' is not allowed for '{ext}'.",
        )

    return safe_name, ext, CANONICAL_MIME_BY_EXT.get(ext, detected_mime)
