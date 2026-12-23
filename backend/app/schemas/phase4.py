from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import ObligationType


class DeadlineLLMItem(BaseModel):
    title: str = Field(max_length=200)
    description: str = Field(default="")
    obligation_type: ObligationType = Field(default=ObligationType.DEADLINE)
    explicit_date: str | None = Field(default=None, description="Explicit YYYY-MM-DD date if stated.")
    relative_expression: str | None = Field(
        default=None,
        description="Exact relative deadline expression, e.g. '30 days after signing'.",
    )
    anchor_event: str | None = Field(
        default=None,
        description="Event the relative date counts from, e.g. 'Effective Date', 'Signing Date', 'Expiration Date'.",
    )
    recurrence_rule: str | None = Field(
        default=None,
        description="e.g. 'Monthly', 'Quarterly', 'Annually', or null.",
    )
    obligated_party: str | None = None
    source_quote: str | None = Field(default=None, description="Verbatim quote from the contract.")
    source_page: int | None = None


class DeadlineExtractionBatchLLM(BaseModel):
    deadlines: list[DeadlineLLMItem] = Field(default_factory=list)


class DeadlineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    document_name: str | None = None
    clause_id: UUID | None
    title: str
    description: str
    obligation_type: ObligationType
    due_date: date | None
    relative_expression: str | None
    anchor_event: str | None
    calculation_explanation: str | None
    recurrence_rule: str | None
    obligated_party: str | None
    source_quote: str | None
    source_page: int | None
    is_completed: bool
    reminder_enabled: bool
    reminder_sent_at: datetime | None
    created_at: datetime


class DeadlineCreateRequest(BaseModel):
    document_id: UUID
    title: str = Field(min_length=1, max_length=255)
    description: str = ""
    obligation_type: ObligationType = ObligationType.DEADLINE
    due_date: date | None = None
    relative_expression: str | None = None
    anchor_date: date | None = None
    anchor_event: str = "Effective Date"
    recurrence_rule: str | None = None
    obligated_party: str | None = None
    source_page: int | None = None
    reminder_enabled: bool = True


class DeadlineUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    due_date: date | None = None
    relative_expression: str | None = None
    anchor_date: date | None = None
    anchor_event: str | None = None
    is_completed: bool | None = None
    reminder_enabled: bool | None = None
