from __future__ import annotations

import logging
from typing import Any

from app.schemas.phase2 import (
    ClauseAnalysisLLMItem,
    ClauseBatchAnalysisLLMOutput,
    DocumentSummaryLLM,
)
from app.services.clauses.heuristics import (
    classify_clause_heuristic,
    detect_ambiguity_and_jurisdiction,
)
from app.services.llm.factory import get_llm_provider, is_llm_configured
from app.services.pii import redact_pii, restore_pii

logger = logging.getLogger(__name__)

ANTI_HALLUCINATION_SYSTEM_PROMPT = """You are LegalEaseAI, a careful plain-language contract analyst for non-lawyers.
MANDATORY RULES:
1. Rely EXCLUSIVELY on the exact contract text supplied by the user.
2. NEVER cite outside case law, statutes, regulations, or legal advice not written in the text.
3. Keep simplified explanations at roughly an 8th-grade reading level — clear, short sentences.
4. Preserve exact numbers, dates, notice periods, percentages, and party names verbatim.
5. Flag vague wording (e.g., "reasonable", "sole discretion") as ambiguous.
6. Flag clauses whose enforceability strongly depends on state or country law (e.g., non-compete, arbitration, liquidated damages, liability caps).
7. Do NOT invent missing terms; write "Not specified" when something is absent.
"""


def _batch_clauses(
    clauses: list[dict[str, Any]],
    max_chars: int = 18000,
    max_items: int = 12,
) -> list[list[dict[str, Any]]]:
    batches: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    chars = 0
    for cl in clauses:
        size = len(str(cl.get("original_text", "")))
        if current and (len(current) >= max_items or chars + size > max_chars):
            batches.append(current)
            current = []
            chars = 0
        current.append(cl)
        chars += size
    if current:
        batches.append(current)
    return batches


async def analyze_document_clauses(
    clauses: list[dict[str, Any]],
    full_text: str,
    pii_redaction_enabled: bool = True,
) -> tuple[dict[int, ClauseAnalysisLLMItem], DocumentSummaryLLM | None, bool]:
    """Generate executive summary & extracted fields FIRST, then analyze clauses resiliently per batch.

    Returns (by_order_index_map, document_summary_or_none, llm_used_bool).
    A single transient API failure on one clause batch never discards the summary or other batches.
    """
    if not is_llm_configured():
        logger.info("No LLM API key configured; applying deterministic clause tags & ambiguity flags only.")
        return {}, None, False

    llm = get_llm_provider()
    doc_summary: DocumentSummaryLLM | None = None
    analyzed_map: dict[int, ClauseAnalysisLLMItem] = {}

    # 1. Generate document-level executive summary & structured fields FIRST
    truncated = full_text[:30000]
    summary_token_map: dict[str, str] = {}
    if pii_redaction_enabled:
        red = redact_pii(truncated)
        doc_for_llm = red.redacted_text
        summary_token_map = red.token_map
    else:
        doc_for_llm = truncated

    summary_prompt = (
        "Read the contract excerpt below and produce:\n"
        "1. A 3-5 sentence plain-English executive summary (grade 8 level).\n"
        "2. An overall risk level (low/medium/high) and up to 6 key risks found in the text.\n"
        "3. Structured fields (document_type, parties, effective_date, end_date, amounts, notice_periods, penalties, governing_law).\n"
        "Quote exact values for dates, amounts, and parties; use null or [] when not stated.\n\n"
        f"{doc_for_llm}"
    )
    try:
        doc_summary = await llm.generate_json(
            system_prompt=ANTI_HALLUCINATION_SYSTEM_PROMPT,
            user_prompt=summary_prompt,
            schema_model=DocumentSummaryLLM,
            temperature=0.0,
        )
        if summary_token_map and doc_summary is not None:
            doc_summary.executive_summary = restore_pii(doc_summary.executive_summary, summary_token_map)
            doc_summary.key_risks = [restore_pii(r, summary_token_map) for r in doc_summary.key_risks]
            doc_summary.extracted_fields.parties = [
                restore_pii(p, summary_token_map) for p in doc_summary.extracted_fields.parties
            ]
    except Exception as exc:
        logger.warning("Executive summary LLM call failed: %s", exc)

    # 2. Analyze clauses in resilient batches (prioritize first 8 batches for huge docs)
    batches = _batch_clauses(clauses)
    for batch_idx, batch in enumerate(batches):
        parts: list[str] = []
        token_maps: dict[int, dict[str, str]] = {}
        for cl in batch:
            idx = int(cl["order_index"])
            raw_text = str(cl["original_text"])[:3500]
            if pii_redaction_enabled:
                redacted = redact_pii(raw_text)
                text_for_llm = redacted.redacted_text
                token_maps[idx] = redacted.token_map
            else:
                text_for_llm = raw_text
                token_maps[idx] = {}

            parts.append(
                f"--- CLAUSE order_index={idx} | number={cl.get('clause_number') or 'N/A'} "
                f"| heading={cl.get('heading') or 'N/A'} ---\n{text_for_llm}"
            )

        user_prompt = (
            "Analyze each contract clause below and return structured plain-language metadata "
            "using the EXACT order_index provided for every clause.\n\n"
            + "\n\n".join(parts)
        )

        try:
            batch_result = await llm.generate_json(
                system_prompt=ANTI_HALLUCINATION_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                schema_model=ClauseBatchAnalysisLLMOutput,
                temperature=0.0,
            )
            for item in batch_result.clauses:
                tmap = token_maps.get(item.order_index, {})
                if tmap:
                    item.simple_explanation = restore_pii(item.simple_explanation, tmap)
                    item.what_this_means = restore_pii(item.what_this_means, tmap)
                    item.obligated_party = restore_pii(item.obligated_party, tmap)
                    item.risk_reason = restore_pii(item.risk_reason, tmap)
                    if item.ambiguity_note:
                        item.ambiguity_note = restore_pii(item.ambiguity_note, tmap)
                analyzed_map[item.order_index] = item
        except Exception as exc:
            logger.warning(
                "Clause analysis batch %d/%d failed (%s); keeping other completed batches.",
                batch_idx + 1,
                len(batches),
                exc,
            )

    llm_used = doc_summary is not None or len(analyzed_map) > 0
    return analyzed_map, doc_summary, llm_used


def apply_heuristic_defaults(clause_row_data: dict[str, Any]) -> dict[str, Any]:
    """Return deterministic tag and ambiguity/jurisdiction flags without fabricating prose."""
    tag = classify_clause_heuristic(clause_row_data.get("heading"), clause_row_data.get("original_text", ""))
    is_amb, is_jur, note = detect_ambiguity_and_jurisdiction(clause_row_data.get("original_text", ""))
    return {
        "tag": tag,
        "is_ambiguous": is_amb,
        "is_jurisdiction_dependent": is_jur,
        "ambiguity_note": note,
    }
