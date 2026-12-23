from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class RedactionResult:
    redacted_text: str
    token_map: dict[str, str] = field(default_factory=dict)

    @property
    def redaction_count(self) -> int:
        return len(self.token_map)


_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_EIN_RE = re.compile(r"\b\d{2}-\d{7}\b")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.\-]?)?(?:\(\d{2,4}\)[\s.\-]?|\d{3}[\s.\-])\d{3}[\s.\-]\d{4}(?!\w)"
)
_CARD_CANDIDATE_RE = re.compile(r"\b(?:\d[ \-]?){13,19}\b")
_BANK_ACCT_RE = re.compile(
    r"(?i)\b((?:account|acct|routing|iban|swift)\s*(?:no\.?|number|#|:)?\s*)([A-Z0-9\-]{6,26})\b"
)


def _passes_luhn(digits_only: str) -> bool:
    if not digits_only.isdigit() or not (13 <= len(digits_only) <= 19):
        return False
    total = 0
    reverse = digits_only[::-1]
    for idx, ch in enumerate(reverse):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


class PIIRedactor:
    """Reversible regex-based PII redactor applied before sending text to external LLMs."""

    def redact(self, text: str) -> RedactionResult:
        if not text:
            return RedactionResult(redacted_text="")

        token_map: dict[str, str] = {}
        reverse_map: dict[str, str] = {}
        counters: dict[str, int] = {}

        def _token_for(category: str, value: str) -> str:
            if value in reverse_map:
                return reverse_map[value]
            idx = counters.get(category, 0) + 1
            counters[category] = idx
            token = f"[{category}_{idx}]"
            token_map[token] = value
            reverse_map[value] = token
            return token

        out = _EMAIL_RE.sub(lambda m: _token_for("EMAIL", m.group(0)), text)
        out = _SSN_RE.sub(lambda m: _token_for("TAX_ID", m.group(0)), out)
        out = _EIN_RE.sub(lambda m: _token_for("EIN", m.group(0)), out)

        def _replace_card(match: re.Match[str]) -> str:
            raw = match.group(0)
            digits = re.sub(r"\D", "", raw)
            if _passes_luhn(digits):
                return _token_for("CARD", raw)
            return raw

        out = _CARD_CANDIDATE_RE.sub(_replace_card, out)
        out = _PHONE_RE.sub(lambda m: _token_for("PHONE", m.group(0)), out)

        def _replace_bank(match: re.Match[str]) -> str:
            prefix, acct = match.group(1), match.group(2)
            # Only redact values containing at least 4 digits
            if sum(1 for c in acct if c.isdigit()) >= 4:
                return f"{prefix}{_token_for('ACCOUNT', acct)}"
            return match.group(0)

        out = _BANK_ACCT_RE.sub(_replace_bank, out)
        return RedactionResult(redacted_text=out, token_map=token_map)

    def restore(self, text: str, token_map: dict[str, str]) -> str:
        if not text or not token_map:
            return text
        out = text
        for token, original in token_map.items():
            out = out.replace(token, original)
        return out


_default_redactor = PIIRedactor()


def redact_pii(text: str) -> RedactionResult:
    return _default_redactor.redact(text)


def restore_pii(text: str, token_map: dict[str, str]) -> str:
    return _default_redactor.restore(text, token_map)
