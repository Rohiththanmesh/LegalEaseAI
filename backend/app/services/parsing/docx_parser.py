from __future__ import annotations

import io
from typing import Any

from docx import Document as DocxDocument
from docx.oxml.ns import qn

from app.services.parsing.pdf_preview import render_text_to_pdf_bytes
from app.services.parsing.text_clean import clean_text, is_likely_heading
from app.services.parsing.types import ParsedDocument, ParsedPage

LINES_PER_SYNTHETIC_PAGE = 42


def _iter_block_items(doc: DocxDocument) -> list[tuple[str, bool]]:
    """Preserve paragraph and table reading order from a DOCX body."""
    items: list[tuple[str, bool]] = []
    body = doc.element.body
    para_map = {p._p: p for p in doc.paragraphs}
    table_map = {t._tbl: t for t in doc.tables}

    for child in body.iterchildren():
        if child.tag == qn("w:p") and child in para_map:
            para = para_map[child]
            text = clean_text(para.text)
            if not text:
                continue
            style_name = (para.style.name or "").lower() if para.style else ""
            is_bold = bool(para.runs) and all(bool(r.bold) for r in para.runs if r.text.strip())
            heading = (
                "heading" in style_name
                or "title" in style_name
                or is_likely_heading(text, is_bold=is_bold)
            )
            items.append((text, heading))
        elif child.tag == qn("w:tbl") and child in table_map:
            table = table_map[child]
            for row in table.rows:
                cells = [clean_text(cell.text) for cell in row.cells]
                row_text = " | ".join(c for c in cells if c)
                if row_text:
                    items.append((row_text, False))
    return items


def parse_docx(docx_bytes: bytes, title: str = "Document") -> ParsedDocument:
    doc = DocxDocument(io.BytesIO(docx_bytes))
    blocks = _iter_block_items(doc)

    pages: list[ParsedPage] = []
    chunk: list[tuple[str, bool]] = []
    line_count = 0
    page_num = 1

    def flush_page(pnum: int, entries: list[tuple[str, bool]]) -> ParsedPage:
        spans: list[dict[str, Any]] = []
        total = max(len(entries), 1)
        for idx, (txt, heading) in enumerate(entries):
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
        return ParsedPage(
            page_number=pnum,
            width=612.0,
            height=792.0,
            text="\n".join(txt for txt, _ in entries),
            is_ocr=False,
            spans=spans,
        )

    for text, heading in blocks:
        estimated_lines = max(1, (len(text) // 90) + 1)
        if chunk and line_count + estimated_lines > LINES_PER_SYNTHETIC_PAGE:
            pages.append(flush_page(page_num, chunk))
            page_num += 1
            chunk = []
            line_count = 0
        chunk.append((text, heading))
        line_count += estimated_lines

    if chunk or not pages:
        pages.append(flush_page(page_num, chunk))

    rendered_pdf = render_text_to_pdf_bytes(title, blocks)
    return ParsedDocument(
        pages=pages,
        is_scanned=False,
        rendered_pdf_bytes=rendered_pdf,
    )
