from __future__ import annotations

import io

from app.core.config import get_settings
from app.services.ocr.factory import get_ocr_provider
from app.services.parsing.text_clean import clean_text, is_likely_heading
from app.services.parsing.types import ParsedDocument, ParsedPage


def parse_image(image_bytes: bytes, language: str | None = None) -> ParsedDocument:
    """OCR PNG/JPG/TIFF (including multi-page TIFF) and wrap into a preview PDF."""
    try:
        from PIL import Image, ImageSequence
    except ImportError as exc:
        raise RuntimeError(
            "Image OCR requires optional extra 'legalease-backend[ocr]' (Pillow/Tesseract). "
            "Upload digital PDF, DOCX, or TXT files on the slim serverless deployment."
        ) from exc

    settings = get_settings()
    lang = language or settings.ocr_language
    threshold = settings.ocr_low_confidence_threshold
    ocr_provider = get_ocr_provider()

    pages: list[ParsedPage] = []
    rgb_frames: list[Image.Image] = []
    confidences: list[float] = []
    low_confidence_pages: list[int] = []

    with Image.open(io.BytesIO(image_bytes)) as img:
        for idx, frame in enumerate(ImageSequence.Iterator(img)):
            page_num = idx + 1
            rgb = frame.convert("RGB")
            rgb_frames.append(rgb.copy())

            buf = io.BytesIO()
            rgb.save(buf, format="PNG")
            ocr_result = ocr_provider.extract_image(
                buf.getvalue(),
                page_number=page_num,
                language=lang,
            )
            confidences.append(ocr_result.confidence)
            is_low = ocr_result.confidence < threshold
            if is_low:
                low_confidence_pages.append(page_num)

            spans = []
            for span in ocr_result.spans:
                span.is_heading = is_likely_heading(span.text)
                spans.append(span.to_dict())

            pages.append(
                ParsedPage(
                    page_number=page_num,
                    width=float(rgb.width),
                    height=float(rgb.height),
                    text=clean_text(ocr_result.text),
                    is_ocr=True,
                    ocr_confidence=ocr_result.confidence,
                    is_low_confidence=is_low,
                    spans=spans,
                )
            )

    rendered_pdf_bytes: bytes | None = None
    if rgb_frames:
        pdf_buf = io.BytesIO()
        first, rest = rgb_frames[0], rgb_frames[1:]
        first.save(pdf_buf, format="PDF", save_all=True, append_images=rest, resolution=150.0)
        rendered_pdf_bytes = pdf_buf.getvalue()

    avg_conf = round(sum(confidences) / len(confidences), 2) if confidences else 0.0
    return ParsedDocument(
        pages=pages,
        is_scanned=True,
        ocr_provider_used=ocr_provider.name,
        ocr_confidence=avg_conf,
        low_confidence_pages=low_confidence_pages,
        rendered_pdf_bytes=rendered_pdf_bytes,
    )
