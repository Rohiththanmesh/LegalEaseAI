from __future__ import annotations

from app.services.parsing.text_clean import clean_text, is_likely_heading


def test_clean_text_joins_soft_hyphens_and_normalizes_whitespace() -> None:
    raw = "This clause covers indemni-\nfication   obligations.\r\n\r\n\r\nNext line\x00."
    cleaned = clean_text(raw)
    assert "indemnification obligations." in cleaned
    assert "\x00" not in cleaned
    assert "\n\n\n" not in cleaned


def test_heading_heuristics() -> None:
    assert is_likely_heading("ARTICLE III. CONFIDENTIALITY") is True
    assert is_likely_heading("4.2 Termination for Cause") is True
    assert is_likely_heading("LIMITATION OF LIABILITY") is True
    assert is_likely_heading("This sentence is much too long and lowercase to be treated as a heading in a contract.") is False
