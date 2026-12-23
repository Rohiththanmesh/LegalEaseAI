from __future__ import annotations

from typing import Any

from charset_normalizer import from_bytes

from app.services.parsing.pdf_preview import render_text_to_pdf_bytes
from app.services.parsing.text_clean import clean_text, is_likely_heading
from app.services.parsing.types import ParsedDocument, ParsedPage

LINES_PER_PAGE = 45


def parse_text(raw_bytes: bytes, title: str = "Document") -> ParsedDocument:
    detected = from_bytes(raw_bytes).best()
    decoded = str(detected) if detected is not None else raw_bytes.decode("utf-8", errors="replace")
    cleaned = clean_text(decoded)
    raw_lines = [line.strip() for line in cleaned.split("\n") if line.strip()]
    blocks = [(line, is_likely_heading(line)) for line in raw_lines]

    pages: list[ParsedPage] = []
    for start in range(0, max(len(blocks), 1), LINES_PER_PAGE):
        slice_blocks = blocks[start : start + LINES_PER_PAGE]
        total = max(len(slice_blocks), 1)
        spans: list[dict[str, Any]] = []
        for idx, (txt, heading) in enumerate(slice_blocks):
            y0 = 0.08 + (idx / total) * 0.84
            y1 = min(0.95, y0 + (0.82 / total))
            spans.append(
                {
                    "text": txt,
                    "x0": 0.08,
                    "y0": round(y0, 5),
                    "x1": 0.92,
                    "y1": round(y1, 5),
                    "block": idx,
                    "line": 0,
                    "confidence": 100.0,
                    "is_heading": heading,
                }
            )
        pages.append(
            ParsedPage(
                page_number=(start // LINES_PER_PAGE) + 1,
                width=612.0,
                height=792.0,
                text="\n".join(txt for txt, _ in slice_blocks),
                is_ocr=False,
                spans=spans,
            )
        )

    rendered_pdf = render_text_to_pdf_bytes(title, blocks)
    return ParsedDocument(
        pages=pages,
        is_scanned=False,
        rendered_pdf_bytes=rendered_pdf,
    )
