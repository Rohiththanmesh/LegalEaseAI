from __future__ import annotations

import html
import logging

logger = logging.getLogger(__name__)


def _render_with_pymupdf(title: str, paragraphs: list[tuple[str, bool]]) -> bytes | None:
    """Zero-GTK fallback PDF generator using PyMuPDF (great for native Windows dev)."""
    try:
        import fitz

        doc = fitz.open()
        page_w, page_h = 612, 792
        margin = 54
        y = margin
        page = doc.new_page(width=page_w, height=page_h)

        def ensure_space(needed: float) -> None:
            nonlocal page, y
            if y + needed > page_h - margin:
                page = doc.new_page(width=page_w, height=page_h)
                y = margin

        page.insert_text((margin, y + 14), title[:85], fontsize=14, fontname="helv")
        y += 30

        for text, is_heading in paragraphs:
            fs = 11.0 if is_heading else 9.5
            line_h = fs * 1.4
            words = text.split()
            line = ""
            lines: list[str] = []
            max_chars = 88 if not is_heading else 72
            for w in words:
                candidate = f"{line} {w}".strip()
                if len(candidate) > max_chars and line:
                    lines.append(line)
                    line = w
                else:
                    line = candidate
            if line:
                lines.append(line)
            if is_heading:
                y += 6
            ensure_space(len(lines) * line_h + 6)
            for ln in lines:
                page.insert_text((margin, y + fs), ln, fontsize=fs, fontname="hebo" if is_heading else "helv")
                y += line_h
            y += 4

        pdf_bytes = doc.tobytes()
        doc.close()
        return pdf_bytes
    except Exception as exc:
        logger.warning("PyMuPDF fallback PDF preview failed: %s", exc)
        return None


def render_text_to_pdf_bytes(title: str, paragraphs: list[tuple[str, bool]]) -> bytes | None:
    """Render structured text (DOCX/TXT) to a clean PDF preview via WeasyPrint or PyMuPDF fallback."""
    try:
        from weasyprint import HTML  # type: ignore[import-untyped]

        blocks: list[str] = []
        for text, is_heading in paragraphs:
            escaped = html.escape(text)
            if is_heading:
                blocks.append(f"<h2>{escaped}</h2>")
            else:
                blocks.append(f"<p>{escaped.replace(chr(10), '<br/>')}</p>")

        doc_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>{html.escape(title)}</title>
<style>
  @page {{ size: letter; margin: 0.75in; }}
  body {{ font-family: Georgia, 'Times New Roman', serif; font-size: 10.5pt; line-height: 1.5; color: #1e293b; }}
  h1 {{ font-size: 14pt; color: #0f172a; border-bottom: 1px solid #cbd5e1; padding-bottom: 6px; margin-bottom: 16px; }}
  h2 {{ font-size: 11.5pt; color: #0f172a; margin-top: 14px; margin-bottom: 4px; }}
  p {{ margin: 0 0 8px 0; text-align: left; }}
</style>
</head>
<body>
<h1>{html.escape(title)}</h1>
{"".join(blocks)}
</body>
</html>"""
        return HTML(string=doc_html).write_pdf()
    except Exception as exc:
        logger.info("WeasyPrint unavailable (%s); falling back to PyMuPDF preview renderer.", exc)
        return _render_with_pymupdf(title, paragraphs)
