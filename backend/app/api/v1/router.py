from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import auth, chat, clauses, cron, deadlines, documents, export, settings

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(documents.router)
api_router.include_router(clauses.router)
api_router.include_router(chat.router)
api_router.include_router(deadlines.router)
api_router.include_router(export.router)
api_router.include_router(settings.router)
api_router.include_router(cron.router)


@api_router.get("/health", tags=["Health"])
async def api_health() -> dict[str, str]:
    return {"status": "ok", "service": "LegalEaseAI API"}
