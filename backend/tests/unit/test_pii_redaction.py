from __future__ import annotations

from app.services.pii import redact_pii, restore_pii


def test_pii_redaction_and_round_trip_restore() -> None:
    text = "Send notice to legal@acme.com or call (555) 234-5678. SSN: 123-45-6789. EIN: 12-3456789. Account: 9876543210."
    res = redact_pii(text)
    assert "legal@acme.com" not in res.redacted_text
    assert "123-45-6789" not in res.redacted_text
    assert "12-3456789" not in res.redacted_text
    assert "9876543210" not in res.redacted_text
    assert res.redaction_count >= 4
    assert restore_pii(res.redacted_text, res.token_map) == text
