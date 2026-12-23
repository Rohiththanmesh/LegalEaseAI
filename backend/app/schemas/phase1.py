from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.db.models import DocumentStatus


# ---------------------------------------------------------------------------
# Auth & User Schemas
# ---------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str


class GoogleAuthRequest(BaseModel):
    id_token: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str
    auth_provider: str
    is_verified: bool
    pii_redaction_default: bool
    email_notifications: bool
    reminder_days_before: int
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class SettingsUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    pii_redaction_default: bool | None = None
    email_notifications: bool | None = None
    reminder_days_before: int | None = Field(default=None, ge=1, le=90)


# ---------------------------------------------------------------------------
# Document Schemas
# ---------------------------------------------------------------------------


class DocumentPageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    page_number: int
    width: float
    height: float
    text: str
    is_ocr: bool
    ocr_confidence: float | None
    is_low_confidence: bool
    spans_json: list[dict[str, Any]] = Field(default_factory=list)


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    original_filename: str
    mime_type: str
    file_ext: str
    file_size_bytes: int
    status: DocumentStatus
    status_message: str
    error_detail: str | None
    is_scanned: bool
    ocr_provider_used: str | None
    ocr_confidence: float | None
    low_confidence_pages: list[int]
    page_count: int
    language: str
    pii_redaction_enabled: bool
    summary_json: dict[str, Any] | None
    extracted_fields_json: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
    processed_at: datetime | None


class DocumentDetailOut(DocumentOut):
    pages: list[DocumentPageOut] = Field(default_factory=list)


class DocumentStatusOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: DocumentStatus
    status_message: str
    error_detail: str | None
    is_scanned: bool
    ocr_provider_used: str | None
    ocr_confidence: float | None
    low_confidence_pages: list[int]
    page_count: int
    processed_at: datetime | None


class UploadResultItem(BaseModel):
    document: DocumentOut | None = None
    filename: str
    success: bool
    error: str | None = None


class MultiUploadResponse(BaseModel):
    results: list[UploadResultItem]


class SignedUrlResponse(BaseModel):
    url: str
    expires_at: int
    ttl_seconds: int
    variant: str
