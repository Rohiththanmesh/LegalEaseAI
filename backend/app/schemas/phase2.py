from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import ClauseTag, RiskLevel


# ---------------------------------------------------------------------------
# LLM Structured Output Schemas
# ---------------------------------------------------------------------------


class ClauseAnalysisLLMItem(BaseModel):
    order_index: int = Field(description="Exact order_index of the clause being analyzed.")
    tag: ClauseTag = Field(description="Best matching legal category tag.")
    simple_explanation: str = Field(
        description="Plain-language explanation at an 8th-grade reading level. Only state facts present in the clause."
    )
    what_this_means: str = Field(
        description="Practical bullet-free summary labeled for a non-lawyer: what they gain, owe, or should watch out for."
    )
    obligated_party: str = Field(
        description="Who has the obligation (e.g., 'Both parties', 'Customer', 'Provider', 'Tenant', or 'Not specified')."
    )
    risk_level: RiskLevel = Field(description="low, medium, or high risk for a typical non-lawyer party.")
    risk_reason: str = Field(description="Brief factual reason for the risk level based solely on this clause.")
    is_ambiguous: bool = Field(
        description="True if wording uses vague or subjective phrases (e.g., 'reasonable', 'promptly', 'sole discretion')."
    )
    is_jurisdiction_dependent: bool = Field(
        description="True if enforceability varies strongly by state/country law (e.g., non-compete, indemnity cap, arbitration)."
    )
    ambiguity_note: str | None = Field(
        default=None,
        description="Short explanation if is_ambiguous or is_jurisdiction_dependent is true; otherwise null.",
    )


class ClauseBatchAnalysisLLMOutput(BaseModel):
    clauses: list[ClauseAnalysisLLMItem]


class ExtractedFieldsLLM(BaseModel):
    document_type: str = Field(default="Legal Agreement", description="e.g., NDA, SaaS Agreement, Lease, Employment Contract.")
    parties: list[str] = Field(default_factory=list, description="Exact party names appearing in the document.")
    effective_date: str | None = Field(default=None, description="Exact effective/signing date text or null.")
    end_date: str | None = Field(default=None, description="Exact termination/expiration date text or null.")
    amounts: list[str] = Field(default_factory=list, description="Exact fees, prices, caps, deposits, or monetary figures.")
    notice_periods: list[str] = Field(default_factory=list, description="Exact notice period phrases (e.g., '30 days prior written notice').")
    penalties: list[str] = Field(default_factory=list, description="Exact late fees, liquidated damages, or penalty terms.")
    governing_law: str | None = Field(default=None, description="Exact governing law or jurisdiction stated in the document.")


class DocumentSummaryLLM(BaseModel):
    executive_summary: str = Field(
        description="3-5 sentence plain-English overview (grade 8 level) strictly grounded in the contract text."
    )
    overall_risk_level: RiskLevel = Field(description="Overall risk rating: low, medium, or high.")
    key_risks: list[str] = Field(
        default_factory=list,
        description="Up to 6 concrete risks found directly in the contract.",
    )
    extracted_fields: ExtractedFieldsLLM = Field(default_factory=ExtractedFieldsLLM)


# ---------------------------------------------------------------------------
# API Response Schemas
# ---------------------------------------------------------------------------


class CrossReferenceOut(BaseModel):
    raw_text: str
    target_label: str
    target_clause_id: str | None = None
    target_clause_number: str | None = None
    target_heading: str | None = None
    target_page: int | None = None


class ClauseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    parent_clause_id: UUID | None
    clause_number: str | None
    heading: str | None
    order_index: int
    tag: ClauseTag
    original_text: str
    page_start: int
    page_end: int
    bboxes_json: list[dict[str, Any]] = Field(default_factory=list)
    simple_explanation: str | None
    what_this_means: str | None
    obligated_party: str | None
    risk_level: RiskLevel | None
    risk_reason: str | None
    is_ambiguous: bool
    is_jurisdiction_dependent: bool
    ambiguity_note: str | None
    cross_refs_json: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime


class AnalyzeTriggerResponse(BaseModel):
    document_id: UUID
    status: str
    clause_count: int
    llm_analyzed: bool
    message: str
