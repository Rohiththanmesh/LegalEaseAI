from __future__ import annotations

import re

_SOFT_HYPHEN_RE = re.compile(r"([A-Za-z])-\n([a-z])")
_MULTI_SPACE_RE = re.compile(r"[ \t\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(raw: str) -> str:
    """Normalize legal text while preserving clause numbering and paragraph breaks."""
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHARS_RE.sub("", text)
    # Re-join words hyphenated across line wraps (e.g. "indemni-\nfication")
    text = _SOFT_HYPHEN_RE.sub(r"\1\2", text)
    lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in text.split("\n")]
    joined = "\n".join(lines)
    joined = _MULTI_NEWLINE_RE.sub("\n\n", joined)
    return joined.strip()


def is_likely_heading(text: str, is_bold: bool = False, font_size: float = 0.0, median_size: float = 11.0) -> bool:
    """Heuristic heading detector used for both PDF spans and OCR lines."""
    stripped = text.strip()
    if not stripped or len(stripped) > 160:
        return False
    if font_size and median_size and font_size >= median_size * 1.15:
        return True
    if is_bold and len(stripped.split()) <= 14:
        return True
    if re.match(r"^(?:ARTICLE|SECTION|CLAUSE|SCHEDULE|EXHIBIT|APPENDIX)\s+[A-Z0-9IVXLCDM]+", stripped, re.IGNORECASE):
        return True
    if re.match(r"^\d+(?:\.\d+){0,3}\.?\s+[A-Z][A-Za-z0-9 ,&'()\-/]{2,80}$", stripped):
        return True
    if stripped.isupper() and 3 <= len(stripped) <= 90 and any(ch.isalpha() for ch in stripped):
        return True
    return False
