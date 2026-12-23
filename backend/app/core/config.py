from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # General
    app_env: str = "development"
    app_name: str = "LegalEaseAI"
    api_prefix: str = "/api/v1"
    frontend_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000"
    dev_local_mode: bool = False
    storage_backend: Literal["s3", "local"] = "s3"
    local_storage_dir: str = "./local_storage"
    task_runner: Literal["celery", "inline"] = "celery"

    # Auth & Encryption
    jwt_secret_key: str = Field(default="dev-only-insecure-secret-change-me")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7
    encryption_master_key: str = Field(
        default="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
    )
    google_client_id: str = ""
    google_client_secret: str = ""

    # Database
    database_url: str = "postgresql+asyncpg://legalease:legalease_dev_password@postgres:5432/legalease"
    database_sync_url: str = "postgresql://legalease:legalease_dev_password@postgres:5432/legalease"

    # Redis & Celery
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/1"
    celery_result_backend: str = "redis://redis:6379/2"

    # S3 / MinIO
    s3_endpoint_url: str = "http://minio:9000"
    s3_public_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin_dev_password"
    s3_bucket_name: str = "legalease-documents"
    s3_region: str = "us-east-1"
    s3_use_ssl: bool = False
    presigned_url_expire_seconds: int = 300

    # Uploads & Malware Scanning
    max_upload_size_mb: int = 25
    allowed_upload_extensions: str = ".pdf,.docx,.txt,.png,.jpg,.jpeg,.tif,.tiff"
    malware_scan_provider: Literal["noop", "clamav"] = "noop"
    clamav_host: str = "clamav"
    clamav_port: int = 3310
    clamav_timeout_seconds: int = 30

    # OCR
    ocr_provider: Literal["tesseract", "azure_di", "aws_textract"] = "tesseract"
    ocr_language: str = "eng"
    ocr_dpi: int = 300
    ocr_low_confidence_threshold: float = 70.0

    azure_di_endpoint: str = ""
    azure_di_key: str = ""

    aws_textract_region: str = "us-east-1"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""

    # LLM & Embeddings
    llm_provider: Literal["gemini", "openai", "anthropic"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-sonnet-latest"

    embedding_provider: Literal["gemini", "openai", "local"] = "gemini"
    embedding_dimension: int = 768
    gemini_embedding_model: str = "gemini-embedding-001"
    openai_embedding_model: str = "text-embedding-3-small"
    local_embedding_model: str = "BAAI/bge-base-en-v1.5"

    reranker_provider: Literal["local", "cohere", "none"] = "local"
    local_reranker_model: str = "BAAI/bge-reranker-base"
    cohere_api_key: str = ""

    default_pii_redaction: bool = True

    # SMTP
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = False
    smtp_from_email: str = "noreply@legalease.local"
    smtp_from_name: str = "LegalEaseAI"

    # Rate limits
    rate_limit_default: str = "120/minute"
    rate_limit_auth: str = "20/minute"
    rate_limit_upload: str = "30/minute"
    rate_limit_chat: str = "40/minute"

    @field_validator("cors_origins")
    @classmethod
    def _strip_cors(cls, v: str) -> str:
        return v.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {
            ext.strip().lower() if ext.strip().startswith(".") else f".{ext.strip().lower()}"
            for ext in self.allowed_upload_extensions.split(",")
            if ext.strip()
        }

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.lower().startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
