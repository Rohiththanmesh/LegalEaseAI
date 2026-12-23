from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any

from app.db.models import ObligationType
from app.schemas.phase4 import DeadlineExtractionBatchLLM, DeadlineLLMItem
from app.services.deadlines.calculator import compute_relative_date, parse_explicit_date
from app.services.llm.factory import get_llm_provider, is_llm_configured
from app.services.pii import redact_pii, restore_pii

logger = logging.getLogger(__name__)

DEADLINE_SYSTEM_PROMPT = """You are LegalEaseAI, a contract obligation and deadline extractor.
RULES:
1. Extract ONLY dates, notice periods, renewal windows, payment due dates, expiry dates, and recurring obligations explicitly stated in the contract.
2. Preserve exact wording in `source_quote` verbatim from the text.
3. For relative terms (e.g., "30 days after signing", "60 days prior to expiration"), put the exact phrase in `relative_expression` and specify `anchor_event` (e.g., "Effective Date", "Signing Date", "Expiration Date").
4. For explicit dates, use YYYY-MM-DD in `explicit_date`.
5. For recurring obligations (e.g., "monthly", "annually", "quarterly"), populate `recurrence_rule`.
6. Do NOT invent deadlines or guess dates not supported by the text.
"""

_REGEX_RELATIVE_SENTENCE = re.compile(
    r"([^.\n]{0,120}\b(?:\d+|thirty|sixty|ninety|fifteen|fourteen)\s+"
    r"(?:business\s+days?|working\s+days?|calendar\s+days?|days?|weeks?|months?|years?)\s+"
    r"(?:after|following|from|prior\s+to|before)[^.\n]{0,120}\.?)",
    re.IGNORECASE,
)


def _guess_obligation_type(text: str) -> ObligationType:
    low = text.lower()
    if "renew" in low:
        return ObligationType.RENEWAL
    if "notice" in low or "terminat" in low:
        return ObligationType.NOTICE_PERIOD
    if "pay" in low or "invoice" in low or "fee" in low or "rent" in low:
        return ObligationType.PAYMENT
    if "expir" in low or "end of the term" in low:
        return ObligationType.EXPIRY
    if any(k in low for k in ("monthly", "quarterly", "annually", "each month", "every year")):
        return ObligationType.RECURRING
    return ObligationType.DEADLINE


def _fallback_regex_extract(clauses: list[dict[str, Any]]) -> list[DeadlineLLMItem]:
    items: list[DeadlineLLMItem] = []
    seen: set[str] = set()
    for cl in clauses:
        text = str(cl.get("original_text", ""))
        page = int(cl.get("page_start", 1))
        for m in _REGEX_RELATIVE_SENTENCE.finditer(text):
            quote = re.sub(r"\s+", " ", m.group(1)).strip()
            key = quote.lower()[:80]
            if key in seen or len(quote) < 16:
                continue
            seen.add(key)
            ob_type = _guess_obligation_type(quote)
            low = quote.lower()
            anchor = "Effective Date"
            if "expir" in low or "renewal" in low:
                anchor = "Expiration Date"
            elif "sign" in low:
                anchor = "Signing Date"
            elif "invoice" in low:
                anchor = "Invoice Date"
            items.append(
                DeadlineLLMItem(
                    title=(cl.get("heading") or ob_type.value.replace("_", " ").title())[:120],
                    description=quote[:300],
                    obligation_type=ob_type,
                    relative_expression=quote,
                    anchor_event=anchor,
                    obligated_party="See clause",
                    source_quote=quote[:400],
                    source_page=page,
                )
            )
            if len(items) >= 20:
                return items
    return items


async def extract_deadlines_from_clauses(
    clauses: list[dict[str, Any]],
    extracted_fields: dict[str, Any] | None = None,
    pii_redaction_enabled: bool = True,
) -> list[dict[str, Any]]:
    """Extract obligations/deadlines and compute absolute dates from anchors when available."""
    fields = extracted_fields or {}
    effective_anchor = parse_explicit_date(fields.get("effective_date"))
    end_anchor = parse_explicit_date(fields.get("end_date"))

    raw_items: list[DeadlineLLMItem]
    if is_llm_configured():
        llm = get_llm_provider()
        joined = "\n\n".join(
            f"[page={c.get('page_start', 1)} | heading={c.get('heading') or 'N/A'}]\n{c['original_text']}"
            for c in clauses[:30]
        )[:26000]
        token_map: dict[str, str] = {}
        payload_text = joined
        if pii_redaction_enabled:
            red = redact_pii(joined)
            payload_text = red.redacted_text
            token_map = red.token_map

        prompt = (
            "Extract all deadlines, notice periods, renewal dates, payment due dates, and "
            "recurring obligations from these contract clauses.\n\n"
            f"{payload_text}"
        )
        try:
            batch = await llm.generate_json(
                system_prompt=DEADLINE_SYSTEM_PROMPT,
                user_prompt=prompt,
                schema_model=DeadlineExtractionBatchLLM,
                temperature=0.0,
            )
            raw_items = batch.deadlines
            if token_map:
                for it in raw_items:
                    it.title = restore_pii(it.title, token_map)
                    it.description = restore_pii(it.description, token_map)
                    if it.obligated_party:
                        it.obligated_party = restore_pii(it.obligated_party, token_map)
                    if it.source_quote:
                        it.source_quote = restore_pii(it.source_quote, token_map)
        except Exception as exc:
            logger.warning("LLM deadline extraction failed; using regex fallback: %s", exc)
            raw_items = _fallback_regex_extract(clauses)
    else:
        raw_items = _fallback_regex_extract(clauses)

    # Resolve absolute dates & build human-readable calculation explanations
    normalized: list[dict[str, Any]] = []
    for item in raw_items:
        due: date | None = None
        explanation = ""
        if item.explicit_date:
            due = parse_explicit_date(item.explicit_date)
            if due:
                explanation = f"Explicit date from contract: {due.isoformat()}"

        if due is None and item.relative_expression:
            anchor_label = item.anchor_event or "Effective Date"
            low_anchor = anchor_label.lower()
            anchor_date = (
                end_anchor
                if any(k in low_anchor for k in ("expir", "end", "renew", "terminat"))
                else effective_anchor
            )
            calc = compute_relative_date(
                item.relative_expression,
                anchor_date=anchor_date,
                anchor_label=anchor_label,
            )
            due = calc.due_date
            explanation = calc.calculation_explanation

        normalized.append(
            {
                "title": item.title[:255],
                "description": item.description,
                "obligation_type": item.obligation_type,
                "due_date": due,
                "relative_expression": (item.relative_expression or "")[:255] or None,
                "anchor_event": (item.anchor_event or "")[:255] or None,
                "calculation_explanation": explanation or None,
                "recurrence_rule": (item.recurrence_rule or "")[:120] or None,
                "obligated_party": (item.obligated_party or "")[:200] or None,
                "source_quote": item.source_quote,
                "source_page": item.source_page,
            }
        )

    return normalized
