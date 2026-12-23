from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Mandatory LLM Output Schema (Anti-Hallucination Contract)
# ---------------------------------------------------------------------------


class LLMClaim(BaseModel):
    text: str = Field(description="One factual statement supported directly by the cited chunk(s).")
    source_chunk_ids: list[str] = Field(
        default_factory=list,
        description="Exact chunk_id values from the provided CONTEXT that support this claim.",
    )
    quote: str = Field(
        default="",
        description="Exact verbatim substring copied word-for-word from one of the cited chunks.",
    )


class LLMQAResponse(BaseModel):
    answer: str = Field(
        description=(
            "Direct, clear answer grounded strictly in the retrieved clauses with inline "
            "citations matching the claim index ([1], [2], etc.). If absent, set not_found=true "
            "and reply 'I couldn't find this in your document'."
        )
    )
    claims: list[LLMClaim] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0, description="Model confidence from 0.0 to 1.0.")
    not_found: bool = Field(
        default=False,
        description="True whenever the provided clauses do not contain enough evidence to answer.",
    )


# ---------------------------------------------------------------------------
# API Schemas
# ---------------------------------------------------------------------------


class ChatSessionCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    document_ids: list[UUID] = Field(min_length=1)


class ChatAskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    document_ids: list[UUID] = Field(min_length=1)
    session_id: UUID | None = None
    top_k: int = Field(default=6, ge=2, le=12)


class CitationOut(BaseModel):
    index: int
    chunk_id: str
    document_id: str
    document_name: str
    clause_id: str | None = None
    clause_number: str | None = None
    clause_heading: str | None = None
    page_start: int
    page_end: int
    quote: str
    bboxes: list[dict[str, Any]] = Field(default_factory=list)
    claim_text: str
    verified: bool


class VerificationReportOut(BaseModel):
    verified_claim_count: int
    dropped_claim_count: int
    raw_llm_confidence: float
    calibrated_confidence: float
    dropped_claims: list[dict[str, Any]] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    disclaimer: str


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    role: str
    content: str
    confidence: float | None
    not_found: bool
    citations_json: list[dict[str, Any]] = Field(default_factory=list)
    flags_json: list[str] = Field(default_factory=list)
    structured_response_json: dict[str, Any] | None = None
    created_at: datetime


class ChatSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    document_ids_json: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ChatSessionDetailOut(ChatSessionOut):
    messages: list[ChatMessageOut] = Field(default_factory=list)


class ChatAskResponse(BaseModel):
    session_id: UUID
    user_message: ChatMessageOut
    assistant_message: ChatMessageOut
    verification: VerificationReportOut
