from __future__ import annotations

import io
import logging
import statistics
from typing import Any

import fitz  # PyMuPDF
import pdfplumber

from app.core.config import get_settings
from app.services.ocr.factory import get_ocr_provider
from app.services.ocr.tesseract import TesseractOCRProvider
from app.services.parsing.text_clean import clean_text, is_likely_heading
from app.services.parsing.types import ParsedDocument, ParsedPage

logger = logging.getLogger(__name__)

# Minimum alphanumeric characters on a page before treating it as scanned / needing OCR
MIN_DIGITAL_TEXT_CHARS = 40


def _extract_digital_spans(page: fitz.Page) -> tuple[str, list[dict[str, Any]]]:
    """Extract normalized text spans with bounding boxes and heading flags via PyMuPDF."""
    width = float(page.rect.width) or 612.0
    height = float(page.rect.height) or 792.0
    raw_dict = page.get_text("dict")

    font_sizes: list[float] = []
    line_records: list[dict[str, Any]] = []

    for block_idx, block in enumerate(raw_dict.get("blocks", [])):
        if block.get("type") != 0:  # text blocks only
            continue
        for line_idx, line in enumerate(block.get("lines", [])):
            parts: list[str] = []
            sizes: list[float] = []
            bold_count = 0
            span_count = 0
            for span in line.get("spans", []):
                txt = span.get("text", "")
                if not txt.strip():
                    continue
                parts.append(txt)
                size = float(span.get("size", 11.0))
                sizes.append(size)
                font_sizes.append(size)
                flags = int(span.get("flags", 0))
                font_name = str(span.get("font", "")).lower()
                if (flags & 16) or "bold" in font_name:
                    bold_count += 1
                span_count += 1

            line_text = clean_text(" ".join(parts))
            if not line_text:
                continue
            bbox = line.get("bbox", [0.0, 0.0, 0.0, 0.0])
            avg_size = sum(sizes) / len(sizes) if sizes else 11.0
            is_bold = span_count > 0 and (bold_count / span_count) >= 0.6
            line_records.append(
                {
                    "text": line_text,
                    "x0": max(0.0, min(1.0, float(bbox[0]) / width)),
                    "y0": max(0.0, min(1.0, float(bbox[1]) / height)),
                    "x1": max(0.0, min(1.0, float(bbox[2]) / width)),
                    "y1": max(0.0, min(1.0, float(bbox[3]) / height)),
                    "block": block_idx,
                    "line": line_idx,
                    "font_size": avg_size,
                    "is_bold": is_bold,
                }
            )

    median_size = statistics.median(font_sizes) if font_sizes else 11.0
    spans: list[dict[str, Any]] = []
    text_lines: list[str] = []
    for rec in line_records:
        heading = is_likely_heading(
            rec["text"],
            is_bold=rec["is_bold"],
            font_size=rec["font_size"],
            median_size=median_size,
        )
        spans.append(
            {
                "text": rec["text"],
                "x0": round(rec["x0"], 5),
                "y0": round(rec["y0"], 5),
                "x1": round(rec["x1"], 5),
                "y1": round(rec["y1"], 5),
                "block": rec["block"],
                "line": rec["line"],
                "confidence": 100.0,
                "is_heading": heading,
            }
        )
        text_lines.append(rec["text"])

    return clean_text("\n".join(text_lines)), spans


def _extract_tables_fallback(pdf_bytes: bytes, page_index: int) -> str:
    """Use pdfplumber to append structured table text if PyMuPDF yielded sparse text."""
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            if page_index >= len(pdf.pages):
                return ""
            page = pdf.pages[page_index]
            tables = page.extract_tables() or []
            rows_out: list[str] = []
            for table in tables:
                for row in table:
                    cleaned = [str(cell).strip() for cell in row if cell and str(cell).strip()]
                    if cleaned:
                        rows_out.append(" | ".join(cleaned))
            return clean_text("\n".join(rows_out))
    except Exception as exc:
        logger.debug("pdfplumber table fallback failed on page %d: %s", page_index + 1, exc)
        return ""


def parse_pdf(pdf_bytes: bytes, language: str | None = None) -> ParsedDocument:
    """Parse digital PDFs directly; OCR scanned pages via pluggable OCRProvider."""
    settings = get_settings()
    lang = language or settings.ocr_language
    threshold = settings.ocr_low_confidence_threshold
    ocr_provider = None
    ocr_pages_count = 0
    ocr_confidences: list[float] = []
    low_confidence_pages: list[int] = []
    parsed_pages: list[ParsedPage] = []

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        for idx, page in enumerate(doc):
            page_num = idx + 1
            width = float(page.rect.width) or 612.0
            height = float(page.rect.height) or 792.0
            text, spans = _extract_digital_spans(page)
            alpha_count = sum(1 for ch in text if ch.isalnum())

            if alpha_count >= MIN_DIGITAL_TEXT_CHARS:
                parsed_pages.append(
                    ParsedPage(
                        page_number=page_num,
                        width=width,
                        height=height,
                        text=text,
                        is_ocr=False,
                        ocr_confidence=None,
                        is_low_confidence=False,
                        spans=spans,
                    )
                )
                continue

            # Try pdfplumber before invoking OCR in case text lives inside tables/forms
            plumber_text = _extract_tables_fallback(pdf_bytes, idx)
            if sum(1 for ch in plumber_text if ch.isalnum()) >= MIN_DIGITAL_TEXT_CHARS:
                parsed_pages.append(
                    ParsedPage(
                        page_number=page_num,
                        width=width,
                        height=height,
                        text=plumber_text,
                        is_ocr=False,
                        ocr_confidence=None,
                        is_low_confidence=False,
                        spans=spans,
                    )
                )
                continue

            # Page is scanned or image-based -> render at configured DPI and OCR
            if ocr_provider is None:
                ocr_provider = get_ocr_provider()
            zoom = settings.ocr_dpi / 72.0
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            ocr_result = ocr_provider.extract_image(
                pix.tobytes("png"),
                page_number=page_num,
                language=lang,
            )
            ocr_pages_count += 1
            ocr_confidences.append(ocr_result.confidence)
            is_low = ocr_result.confidence < threshold
            if is_low:
                low_confidence_pages.append(page_num)

            ocr_spans = []
            for span in ocr_result.spans:
                span.is_heading = is_likely_heading(span.text)
                ocr_spans.append(span.to_dict())

            parsed_pages.append(
                ParsedPage(
                    page_number=page_num,
                    width=width,
                    height=height,
                    text=clean_text(ocr_result.text),
                    is_ocr=True,
                    ocr_confidence=ocr_result.confidence,
                    is_low_confidence=is_low,
                    spans=ocr_spans,
                )
            )

    is_scanned = ocr_pages_count > 0
    rendered_pdf_bytes: bytes | None = None
    if is_scanned and ocr_provider is not None and isinstance(ocr_provider, TesseractOCRProvider):
        # Embed selectable text layer so the viewer PDF matches OCR text
        rendered_pdf_bytes = ocr_provider.make_searchable_pdf(pdf_bytes, language=lang)

    avg_ocr_conf = (
        round(sum(ocr_confidences) / len(ocr_confidences), 2) if ocr_confidences else None
    )

    return ParsedDocument(
        pages=parsed_pages,
        is_scanned=is_scanned,
        ocr_provider_used=ocr_provider.name if ocr_provider else None,
        ocr_confidence=avg_ocr_conf,
        low_confidence_pages=low_confidence_pages,
        rendered_pdf_bytes=rendered_pdf_bytes,
    )
