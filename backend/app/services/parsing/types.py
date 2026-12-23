from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ParsedPage:
    page_number: int
    width: float
    height: float
    text: str
    is_ocr: bool = False
    ocr_confidence: float | None = None
    is_low_confidence: bool = False
    spans: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ParsedDocument:
    pages: list[ParsedPage]
    is_scanned: bool = False
    ocr_provider_used: str | None = None
    ocr_confidence: float | None = None
    low_confidence_pages: list[int] = field(default_factory=list)
    rendered_pdf_bytes: bytes | None = None
