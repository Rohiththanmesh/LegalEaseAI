from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Computed,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import get_settings
from app.db.base import Base

_IS_SQLITE = get_settings().is_sqlite

JSONType = JSON().with_variant(JSONB(), "postgresql")

if _IS_SQLITE:
    EmbeddingType: Any = JSON()
    SearchVectorType: Any = Text
    CHUNK_TABLE_ARGS: tuple[Any, ...] = ()
else:
    from pgvector.sqlalchemy import Vector

    EmbeddingType = JSON().with_variant(Vector(768), "postgresql")
    SearchVectorType = TSVECTOR
    CHUNK_TABLE_ARGS = (
        Index("ix_chunks_search_vector", "search_vector", postgresql_using="gin"),
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


class DocumentStatus(str, enum.Enum):
    PENDING = "pending"
    SCANNING = "scanning"
    PARSING = "parsing"
    OCR = "ocr"
    ANALYZING = "analyzing"
    INDEXING = "indexing"
    READY = "ready"
    FAILED = "failed"


class ClauseTag(str, enum.Enum):
    PARTIES = "Parties"
    TERM = "Term"
    PAYMENT = "Payment"
    TERMINATION = "Termination"
    RENEWAL = "Renewal"
    LIABILITY = "Liability"
    INDEMNITY = "Indemnity"
    CONFIDENTIALITY = "Confidentiality"
    IP = "IP"
    DISPUTE_RESOLUTION = "Dispute Resolution"
    GOVERNING_LAW = "Governing Law"
    NON_COMPETE = "Non-compete"
    FORCE_MAJEURE = "Force Majeure"
    OTHER = "Other"


class RiskLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ObligationType(str, enum.Enum):
    DEADLINE = "deadline"
    NOTICE_PERIOD = "notice_period"
    RENEWAL = "renewal"
    PAYMENT = "payment"
    RECURRING = "recurring"
    EXPIRY = "expiry"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    auth_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Privacy & notification preferences
    pii_redaction_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    email_notifications: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reminder_days_before: Mapped[int] = mapped_column(Integer, nullable=False, default=7)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    documents: Mapped[list[Document]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    chat_sessions: Mapped[list[ChatSession]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    deadlines: Mapped[list[Deadline]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_ext: Mapped[str] = mapped_column(String(20), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    # Encrypted storage object reference (S3/MinIO or local encrypted dir)
    storage_key: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    encrypted_dek: Mapped[str] = mapped_column(Text, nullable=False)
    rendered_pdf_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    rendered_pdf_dek: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Pipeline status
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus, name="document_status", native_enum=False),
        nullable=False,
        default=DocumentStatus.PENDING,
        index=True,
    )
    status_message: Mapped[str] = mapped_column(
        String(500), nullable=False, default="Queued for processing"
    )
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Extraction / OCR metadata
    is_scanned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ocr_provider_used: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    low_confidence_pages: Mapped[list[int]] = mapped_column(JSONType, nullable=False, default=list)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="eng")
    pii_redaction_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Structured analysis output
    summary_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    extracted_fields_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="documents")
    pages: Mapped[list[DocumentPage]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="DocumentPage.page_number"
    )
    clauses: Mapped[list[Clause]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="Clause.order_index"
    )
    chunks: Mapped[list[Chunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="Chunk.chunk_index"
    )
    deadlines: Mapped[list[Deadline]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentPage(Base):
    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_id", "page_number", name="uq_document_page_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[float] = mapped_column(Float, nullable=False, default=612.0)
    height: Mapped[float] = mapped_column(Float, nullable=False, default=792.0)
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_ocr: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_low_confidence: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    spans_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)

    document: Mapped[Document] = relationship(back_populates="pages")


class Clause(Base):
    __tablename__ = "clauses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_clause_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("clauses.id", ondelete="SET NULL"), nullable=True
    )
    clause_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    heading: Mapped[str | None] = mapped_column(String(300), nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    tag: Mapped[ClauseTag] = mapped_column(
        Enum(ClauseTag, name="clause_tag", native_enum=False),
        nullable=False,
        default=ClauseTag.OTHER,
        index=True,
    )
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    page_start: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    page_end: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    bboxes_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)

    # Plain-language simplification
    simple_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_this_means: Mapped[str | None] = mapped_column(Text, nullable=True)
    obligated_party: Mapped[str | None] = mapped_column(String(200), nullable=True)
    risk_level: Mapped[RiskLevel | None] = mapped_column(
        Enum(RiskLevel, name="risk_level", native_enum=False), nullable=True
    )
    risk_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_ambiguous: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_jurisdiction_dependent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ambiguity_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    cross_refs_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    document: Mapped[Document] = relationship(back_populates="clauses")
    chunks: Mapped[list[Chunk]] = relationship(back_populates="clause")


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = CHUNK_TABLE_ARGS

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    clause_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("clauses.id", ondelete="SET NULL"), nullable=True, index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    page_start: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    page_end: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bboxes_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)

    if _IS_SQLITE:
        search_vector: Mapped[str | None] = mapped_column(Text, nullable=True)
    else:
        search_vector: Mapped[Any] = mapped_column(
            SearchVectorType,
            Computed("to_tsvector('english', coalesce(content, ''))", persisted=True),
            nullable=True,
        )
    embedding: Mapped[list[float] | None] = mapped_column(EmbeddingType, nullable=True)

    document: Mapped[Document] = relationship(back_populates="chunks")
    clause: Mapped[Clause | None] = relationship(back_populates="chunks")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="New conversation")
    document_ids_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(back_populates="chat_sessions")
    messages: Mapped[list[ChatMessage]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="ChatMessage.created_at"
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    structured_response_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    not_found: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    citations_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    flags_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped[ChatSession] = relationship(back_populates="messages")


class Deadline(Base):
    __tablename__ = "deadlines"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    clause_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("clauses.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    obligation_type: Mapped[ObligationType] = mapped_column(
        Enum(ObligationType, name="obligation_type", native_enum=False),
        nullable=False,
        default=ObligationType.DEADLINE,
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    relative_expression: Mapped[str | None] = mapped_column(String(255), nullable=True)
    anchor_event: Mapped[str | None] = mapped_column(String(255), nullable=True)
    calculation_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    recurrence_rule: Mapped[str | None] = mapped_column(String(120), nullable=True)
    obligated_party: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reminder_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    document: Mapped[Document] = relationship(back_populates="deadlines")
    user: Mapped[User] = relationship(back_populates="deadlines")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    query_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_chunk_ids_json: Mapped[list[str] | None] = mapped_column(JSONType, nullable=True)
    verification_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
