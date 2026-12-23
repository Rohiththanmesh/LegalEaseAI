"""Seed script creating a demo user and ingesting the 3 synthetic sample contracts.

Run inside the api container:
    docker compose exec api python scripts/seed.py
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password, sha256_hex
from app.db.base import Base
from app.db.models import Document, DocumentStatus, User
from app.db.session import SyncSessionLocal, sync_engine
from app.services.storage import get_storage_service
from app.workers.tasks import ingest_document_task

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("seed")

DEMO_EMAIL = "demo@legalease.ai"
DEMO_PASSWORD = "DemoPass123!"
CONTRACTS_DIR = Path(__file__).resolve().parent.parent / "eval" / "contracts"


def seed() -> None:
    if get_settings().is_sqlite or get_settings().dev_local_mode:
        Base.metadata.create_all(bind=sync_engine)
    storage = get_storage_service()
    storage.ensure_bucket()

    with SyncSessionLocal() as db:
        user = db.execute(select(User).where(User.email == DEMO_EMAIL)).scalar_one_or_none()
        if user is None:
            user = User(
                email=DEMO_EMAIL,
                full_name="Demo User",
                hashed_password=hash_password(DEMO_PASSWORD),
                auth_provider="local",
                is_verified=True,
                pii_redaction_default=True,
                email_notifications=True,
                reminder_days_before=7,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            logger.info("Created demo user: %s / %s", DEMO_EMAIL, DEMO_PASSWORD)
        else:
            logger.info("Demo user already exists: %s", DEMO_EMAIL)

        for path in sorted(CONTRACTS_DIR.glob("*.txt")):
            existing = db.execute(
                select(Document).where(Document.user_id == user.id, Document.filename == path.name)
            ).scalar_one_or_none()
            if existing is not None:
                logger.info("Skipping existing sample document: %s", path.name)
                continue

            raw = path.read_bytes()
            doc_id = uuid.uuid4()
            storage_key = f"users/{user.id}/documents/{doc_id}/original.txt"
            wrapped_dek = storage.put_encrypted(storage_key, raw, content_type="text/plain")

            doc = Document(
                id=doc_id,
                user_id=user.id,
                filename=path.name,
                original_filename=path.name,
                mime_type="text/plain",
                file_ext=".txt",
                file_size_bytes=len(raw),
                sha256_hash=sha256_hex(raw),
                storage_key=storage_key,
                encrypted_dek=wrapped_dek,
                status=DocumentStatus.PENDING,
                status_message="Queued from seed script",
                language="eng",
                pii_redaction_enabled=True,
            )
            db.add(doc)
            db.commit()
            logger.info("Ingesting sample contract: %s (%s)", path.name, doc.id)
            ingest_document_task(str(doc.id))

    logger.info("Seeding complete.")


if __name__ == "__main__":
    seed()
