from __future__ import annotations

from app.services.parsing.docx_parser import parse_docx
from app.services.parsing.image_parser import parse_image
from app.services.parsing.pdf_parser import parse_pdf
from app.services.parsing.text_parser import parse_text
from app.services.parsing.types import ParsedDocument

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}


def parse_document_bytes(
    content: bytes,
    file_ext: str,
    title: str = "Document",
    language: str | None = None,
) -> ParsedDocument:
    """Dispatch document bytes to the appropriate parser (with OCR when needed)."""
    ext = file_ext.lower()
    if ext == ".pdf":
        return parse_pdf(content, language=language)
    if ext == ".docx":
        return parse_docx(content, title=title)
    if ext in IMAGE_EXTENSIONS:
        return parse_image(content, language=language)
    if ext == ".txt":
        return parse_text(content, title=title)
    raise ValueError(f"Unsupported file extension for parsing: {ext}")
