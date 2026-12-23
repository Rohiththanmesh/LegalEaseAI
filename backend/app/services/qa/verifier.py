from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.schemas.phase3 import LLMQAResponse
from app.services.qa.prompts import LEGAL_DISCLAIMER, NOT_FOUND_MESSAGE

_WHITESPACE_RE = re.compile(r"\s+")
_SMART_TRANS = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u00a0": " ",
    }
)

# Extract concrete numbers, currency amounts, percentages, and numeric/month dates
_NUMBER_RE = re.compile(
    r"(?:\$|€|£|USD\s*|EUR\s*|GBP\s*|INR\s*)?\d+(?:,\d{3})*(?:\.\d+)?%?",
    re.IGNORECASE,
)
_MONTH_DATE_RE = re.compile(
    r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?,?\s*\d{2,4}\b",
    re.IGNORECASE,
)
# Proper multi-word entities (e.g. "Acme Corp", "Delaware", "Beta LLC") inside claims
_ENTITY_RE = re.compile(
    r"\b(?:[A-Z][a-zA-Z&]+(?:\s+(?:Inc|LLC|Ltd|Corp|Corporation|Company|LLP|LP|Co|Pte|PLC|GmbH)\.?)?"
    r"(?:\s+[A-Z][a-zA-Z&]+(?:\.?)?)+)\b"
)
_COMMON_NON_ENTITIES = {
    "the agreement",
    "this agreement",
    "the contract",
    "this contract",
    "the customer",
    "the provider",
    "the client",
    "the company",
    "the vendor",
    "either party",
    "both parties",
    "written notice",
    "effective date",
    "initial term",
    "renewal term",
    "confidential information",
    "intellectual property",
    "force majeure",
    "governing law",
    "dispute resolution",
    "united states",
    "new york",
}


def normalize_for_match(text: str) -> str:
    """Normalize quotes, dashes, and whitespace while keeping words/numbers verbatim."""
    return _WHITESPACE_RE.sub(" ", (text or "").translate(_SMART_TRANS)).strip().lower()


def _normalize_number_token(raw: str) -> str:
    cleaned = raw.lower().translate(_SMART_TRANS)
    cleaned = re.sub(r"^(?:usd|eur|gbp|inr|\$|€|£)\s*", "", cleaned)
    return cleaned.replace(",", "").strip()


def check_quote_verbatim(quote: str, source_text: str) -> bool:
    q = normalize_for_match(quote).strip("\"'.,;:")
    if len(q) < 8:
        return False
    src = normalize_for_match(source_text)
    return q in src


def check_numbers_and_dates_supported(claim_text: str, source_text: str) -> list[str]:
    """Ensure every number, percentage, currency value, and explicit date in claim appears in source."""
    issues: list[str] = []
    src_norm = normalize_for_match(source_text)
    src_nums = {_normalize_number_token(m.group(0)) for m in _NUMBER_RE.finditer(source_text)}

    for match in _NUMBER_RE.finditer(claim_text):
        tok = _normalize_number_token(match.group(0))
        if not tok:
            continue
        # Ignore tiny ordinal markers like citation numbers [1], [2]
        if re.search(rf"\[{re.escape(tok)}\]", claim_text):
            continue
        if tok not in src_nums and tok not in src_norm.replace(",", ""):
            issues.append(f"Number/value '{match.group(0)}' not found in cited source.")

    for match in _MONTH_DATE_RE.finditer(claim_text):
        date_norm = normalize_for_match(match.group(0))
        if date_norm not in src_norm:
            issues.append(f"Date '{match.group(0)}' not found verbatim in cited source.")

    return issues


def check_party_names_supported(claim_text: str, source_text: str) -> list[str]:
    """Ensure capitalized multi-word names/entities in claim appear in the cited source."""
    issues: list[str] = []
    src_norm = normalize_for_match(source_text)

    for match in _ENTITY_RE.finditer(claim_text):
        entity = match.group(0).strip()
        ent_norm = normalize_for_match(entity)
        if ent_norm in _COMMON_NON_ENTITIES or len(ent_norm) < 4:
            continue
        # Allow partial match if core proper noun token exists in source
        if ent_norm not in src_norm:
            issues.append(f"Name/entity '{entity}' not found in cited source.")
    return issues


@dataclass
class VerificationOutput:
    final_answer: str
    not_found: bool
    calibrated_confidence: float
    raw_llm_confidence: float
    citations: list[dict[str, Any]] = field(default_factory=list)
    dropped_claims: list[dict[str, Any]] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    disclaimer: str = LEGAL_DISCLAIMER

    def to_audit_dict(self) -> dict[str, Any]:
        return {
            "not_found": self.not_found,
            "verified_claim_count": len(self.citations),
            "dropped_claim_count": len(self.dropped_claims),
            "raw_llm_confidence": self.raw_llm_confidence,
            "calibrated_confidence": self.calibrated_confidence,
            "dropped_claims": self.dropped_claims,
            "flags": self.flags,
        }


def verify_qa_response(
    llm_output: LLMQAResponse,
    retrieved_chunks_by_id: dict[str, dict[str, Any]],
) -> VerificationOutput:
    """Deterministically verify LLM claims against retrieved chunks and drop unsupported ones."""
    flags: list[str] = []

    if llm_output.not_found or not llm_output.claims:
        return VerificationOutput(
            final_answer=NOT_FOUND_MESSAGE,
            not_found=True,
            calibrated_confidence=0.0,
            raw_llm_confidence=round(float(llm_output.confidence), 3),
            citations=[],
            dropped_claims=[],
            flags=["not_found"],
        )

    verified_citations: list[dict[str, Any]] = []
    dropped_claims: list[dict[str, Any]] = []
    has_low_ocr = False
    has_ambiguous = False
    has_jurisdiction = False

    for claim in llm_output.claims:
        valid_ids = [cid for cid in claim.source_chunk_ids if cid in retrieved_chunks_by_id]
        issues: list[str] = []

        if not valid_ids:
            issues.append("Cited chunk ID does not exist in retrieved context.")
            dropped_claims.append({"text": claim.text, "quote": claim.quote, "issues": issues})
            continue

        combined_source = "\n\n".join(str(retrieved_chunks_by_id[cid]["content"]) for cid in valid_ids)
        quote_ok = any(
            check_quote_verbatim(claim.quote, str(retrieved_chunks_by_id[cid]["content"]))
            for cid in valid_ids
        )
        if not quote_ok:
            issues.append("Quoted text was not found verbatim in the cited chunk(s).")

        issues.extend(check_numbers_and_dates_supported(claim.text, combined_source))
        issues.extend(check_party_names_supported(claim.text, combined_source))

        if issues:
            dropped_claims.append(
                {
                    "text": claim.text,
                    "quote": claim.quote,
                    "source_chunk_ids": valid_ids,
                    "issues": issues,
                }
            )
            continue

        # Select the exact chunk containing the verbatim quote for PDF jump/highlight
        primary_id = next(
            (
                cid
                for cid in valid_ids
                if check_quote_verbatim(claim.quote, str(retrieved_chunks_by_id[cid]["content"]))
            ),
            valid_ids[0],
        )
        src = retrieved_chunks_by_id[primary_id]
        if src.get("low_confidence_pages"):
            has_low_ocr = True
        if src.get("is_ambiguous"):
            has_ambiguous = True
        if src.get("is_jurisdiction_dependent"):
            has_jurisdiction = True

        idx = len(verified_citations) + 1
        verified_citations.append(
            {
                "index": idx,
                "chunk_id": primary_id,
                "document_id": src["document_id"],
                "document_name": src["document_name"],
                "clause_id": src.get("clause_id"),
                "clause_number": src.get("clause_number"),
                "clause_heading": src.get("clause_heading"),
                "page_start": src["page_start"],
                "page_end": src["page_end"],
                "quote": claim.quote,
                "bboxes": src.get("bboxes", []),
                "claim_text": claim.text,
                "verified": True,
            }
        )

    if not verified_citations:
        flags.extend(["not_found", "all_claims_dropped"])
        return VerificationOutput(
            final_answer=NOT_FOUND_MESSAGE,
            not_found=True,
            calibrated_confidence=0.0,
            raw_llm_confidence=round(float(llm_output.confidence), 3),
            citations=[],
            dropped_claims=dropped_claims,
            flags=flags,
        )

    # Build grounded answer text with verified [1][2] inline markers if any claim was dropped
    if dropped_claims:
        flags.append("partial_verification")
        final_answer = " ".join(f"{c['claim_text']} [{c['index']}]" for c in verified_citations)
    else:
        final_answer = llm_output.answer.strip()
        # Ensure inline citation markers are present when model forgot them
        if "[1]" not in final_answer:
            final_answer = " ".join(f"{c['claim_text']} [{c['index']}]" for c in verified_citations)

    if has_low_ocr:
        flags.append("low_ocr_quality")
    if has_ambiguous:
        flags.append("ambiguous_clause")
    if has_jurisdiction:
        flags.append("jurisdiction_dependent")

    # Calibrate confidence conservatively using verification survival rate + OCR penalty
    total_claims = len(verified_citations) + len(dropped_claims)
    survival_ratio = len(verified_citations) / max(total_claims, 1)
    calibrated = min(float(llm_output.confidence), 0.98) * survival_ratio
    if has_low_ocr:
        calibrated *= 0.8
    if has_ambiguous:
        calibrated *= 0.92
    calibrated = round(max(0.05, min(1.0, calibrated)), 3)

    return VerificationOutput(
        final_answer=final_answer,
        not_found=False,
        calibrated_confidence=calibrated,
        raw_llm_confidence=round(float(llm_output.confidence), 3),
        citations=verified_citations,
        dropped_claims=dropped_claims,
        flags=flags,
    )
