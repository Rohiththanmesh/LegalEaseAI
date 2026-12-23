from __future__ import annotations

import base64
import hashlib
import os
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pwdlib import PasswordHash

from app.core.config import get_settings

password_hash = PasswordHash.recommended()


def hash_password(plain_password: str) -> str:
    return password_hash.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_hash.verify(plain_password, hashed_password)


def create_access_token(user_id: UUID | str, email: str) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(user_id: UUID | str) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": "refresh",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.refresh_token_expire_days)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str, expected_type: str = "access") -> dict[str, Any]:
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
    )
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError(f"Expected {expected_type} token")
    return payload


# ---------------------------------------------------------------------------
# AES-256-GCM Envelope Encryption for files at rest in S3 / MinIO
# ---------------------------------------------------------------------------

def _get_master_key() -> bytes:
    """Derive a guaranteed 32-byte AES key from ENCRYPTION_MASTER_KEY."""
    raw = get_settings().encryption_master_key.encode("utf-8")
    try:
        decoded = base64.urlsafe_b64decode(raw)
        if len(decoded) == 32:
            return decoded
    except Exception:
        pass
    # Deterministic SHA-256 fallback only when a passphrase string is supplied
    return hashlib.sha256(raw).digest()


def encrypt_bytes_envelope(plaintext: bytes) -> tuple[bytes, str]:
    """Encrypt bytes with a random per-file DEK, wrapped by the master key.

    Returns (ciphertext_with_nonce, base64_wrapped_dek).
    """
    dek = os.urandom(32)
    data_nonce = os.urandom(12)
    ciphertext = AESGCM(dek).encrypt(data_nonce, plaintext, None)

    master_nonce = os.urandom(12)
    wrapped_dek = AESGCM(_get_master_key()).encrypt(master_nonce, dek, None)
    wrapped_b64 = base64.urlsafe_b64encode(master_nonce + wrapped_dek).decode("ascii")
    return data_nonce + ciphertext, wrapped_b64


def decrypt_bytes_envelope(payload: bytes, wrapped_dek_b64: str) -> bytes:
    """Unwrap the per-file DEK using the master key and decrypt payload."""
    wrapped_raw = base64.urlsafe_b64decode(wrapped_dek_b64.encode("ascii"))
    master_nonce, wrapped_dek = wrapped_raw[:12], wrapped_raw[12:]
    dek = AESGCM(_get_master_key()).decrypt(master_nonce, wrapped_dek, None)

    data_nonce, ciphertext = payload[:12], payload[12:]
    return AESGCM(dek).decrypt(data_nonce, ciphertext, None)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
