from __future__ import annotations

import hashlib
import hmac
import logging
import time
from pathlib import Path
from typing import Any
from uuid import UUID

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings
from app.core.security import decrypt_bytes_envelope, encrypt_bytes_envelope

logger = logging.getLogger(__name__)


class BaseStorageService:
    """Common HMAC-signed preview URL generation for encrypted object storage."""

    def sign_document_access_url(
        self,
        document_id: UUID | str,
        user_id: UUID | str,
        variant: str = "viewer",
        expires_in: int | None = None,
    ) -> dict[str, Any]:
        settings = get_settings()
        ttl = expires_in or settings.presigned_url_expire_seconds
        expires = int(time.time()) + ttl
        sig = compute_file_signature(str(document_id), str(user_id), variant, expires)
        path = (
            f"{settings.api_prefix}/documents/{document_id}/file"
            f"?variant={variant}&expires={expires}&uid={user_id}&sig={sig}"
        )
        return {"path": path, "expires_at": expires, "ttl_seconds": ttl}


class StorageService(BaseStorageService):
    """S3-compatible object storage with AES-256-GCM envelope encryption at rest."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.bucket = self.settings.s3_bucket_name
        self._client = boto3.client(
            "s3",
            endpoint_url=self.settings.s3_endpoint_url or None,
            aws_access_key_id=self.settings.s3_access_key,
            aws_secret_access_key=self.settings.s3_secret_key,
            region_name=self.settings.s3_region,
            use_ssl=self.settings.s3_use_ssl,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def ensure_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=self.bucket)
        except ClientError:
            self._client.create_bucket(Bucket=self.bucket)

    def put_encrypted(
        self,
        key: str,
        plaintext: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        ciphertext, wrapped_dek = encrypt_bytes_envelope(plaintext)
        self._client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=ciphertext,
            ContentType="application/octet-stream",
            Metadata={"original-content-type": content_type, "encrypted": "aes-256-gcm-envelope"},
        )
        return wrapped_dek

    def get_decrypted(self, key: str, wrapped_dek: str) -> bytes:
        response = self._client.get_object(Bucket=self.bucket, Key=key)
        ciphertext = response["Body"].read()
        return decrypt_bytes_envelope(ciphertext, wrapped_dek)

    def delete_object(self, key: str) -> None:
        try:
            self._client.delete_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            logger.warning("Failed to delete S3 object %s: %s", key, exc)

    def create_s3_presigned_url(self, key: str, expires_in: int | None = None) -> str:
        ttl = expires_in or self.settings.presigned_url_expire_seconds
        public_client = boto3.client(
            "s3",
            endpoint_url=self.settings.s3_public_endpoint_url or self.settings.s3_endpoint_url or None,
            aws_access_key_id=self.settings.s3_access_key,
            aws_secret_access_key=self.settings.s3_secret_key,
            region_name=self.settings.s3_region,
            use_ssl=self.settings.s3_use_ssl,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        return public_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=ttl,
        )


class LocalEncryptedStorageService(BaseStorageService):
    """Encrypted local filesystem backend for running without MinIO/Docker."""

    def __init__(self, base_dir: str | None = None) -> None:
        raw_dir = base_dir or get_settings().effective_local_storage_dir
        self.base_dir = Path(raw_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, key: str) -> Path:
        target = (self.base_dir / key.lstrip("/\\")).resolve()
        if not str(target).startswith(str(self.base_dir)):
            raise ValueError("Invalid storage key path.")
        return target

    def ensure_bucket(self) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def put_encrypted(
        self,
        key: str,
        plaintext: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        ciphertext, wrapped_dek = encrypt_bytes_envelope(plaintext)
        path = self._safe_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(ciphertext)
        return wrapped_dek

    def get_decrypted(self, key: str, wrapped_dek: str) -> bytes:
        ciphertext = self._safe_path(key).read_bytes()
        return decrypt_bytes_envelope(ciphertext, wrapped_dek)

    def delete_object(self, key: str) -> None:
        try:
            path = self._safe_path(key)
            if path.exists():
                path.unlink()
        except Exception as exc:
            logger.warning("Failed to delete local encrypted file %s: %s", key, exc)


def compute_file_signature(document_id: str, user_id: str, variant: str, expires: int) -> str:
    secret = get_settings().jwt_secret_key.encode("utf-8")
    message = f"{document_id}:{user_id}:{variant}:{expires}".encode("utf-8")
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


def verify_file_signature(
    document_id: str, user_id: str, variant: str, expires: int, sig: str
) -> bool:
    if expires < int(time.time()):
        return False
    expected = compute_file_signature(document_id, user_id, variant, expires)
    return hmac.compare_digest(expected, sig)


def get_storage_service() -> BaseStorageService:
    settings = get_settings()
    if settings.storage_backend == "local" or settings.dev_local_mode:
        return LocalEncryptedStorageService(settings.effective_local_storage_dir)
    return StorageService()
