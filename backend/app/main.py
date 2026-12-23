from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.rate_limit import limiter
from app.db import models  # noqa: F401 - register models before create_all
from app.db.base import Base
from app.db.session import sync_engine
from app.services.storage import get_storage_service

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    logger.info(
        "Starting %s (env=%s, local_mode=%s, db=%s, storage=%s, runner=%s)",
        settings.app_name,
        settings.app_env,
        settings.dev_local_mode,
        "sqlite" if settings.is_sqlite else "postgres",
        settings.storage_backend,
        settings.effective_task_runner,
    )
    if settings.app_env.lower() == "production":
        insecure = []
        if (
            "change-me" in settings.jwt_secret_key
            or "replace-with" in settings.jwt_secret_key
            or "local-dev" in settings.jwt_secret_key
        ):
            insecure.append("JWT_SECRET_KEY")
        if (
            settings.encryption_master_key.startswith("MDEyMzQ1")
            or "REPLACE_WITH" in settings.encryption_master_key
        ):
            insecure.append("ENCRYPTION_MASTER_KEY")
        if insecure:
            raise RuntimeError(
                f"Refusing to start in production with insecure default secret(s): {', '.join(insecure)}"
            )
    if settings.is_sqlite or settings.dev_local_mode or settings.auto_init_db:
        try:
            if not settings.is_sqlite:
                with sync_engine.begin() as conn:
                    conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
                    conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm;"))
            Base.metadata.create_all(bind=sync_engine)
        except Exception as exc:
            logger.warning("Database auto-init check deferred: %s", exc)
    try:
        get_storage_service().ensure_bucket()
    except Exception as exc:
        logger.warning("Storage bucket check deferred: %s", exc)
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="LegalEaseAI API",
        version="0.1.0",
        description=(
            "Contract simplification, clause extraction, OCR ingestion, "
            "cited RAG Q&A, and deadline tracking API. "
            "Informational only — not legal advice."
        ),
        openapi_url=f"{settings.api_prefix}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.state.limiter = limiter
    app.add_middleware(SlowAPIMiddleware)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Please try again shortly."},
        )

    @app.get("/healthz", tags=["Health"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
