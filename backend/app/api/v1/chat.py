from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.db.models import ChatSession, Document, User
from app.db.session import get_db
from app.schemas.phase3 import (
    ChatAskRequest,
    ChatAskResponse,
    ChatMessageOut,
    ChatSessionCreateRequest,
    ChatSessionDetailOut,
    ChatSessionOut,
)
from app.services.qa.rag import answer_question_with_rag

router = APIRouter(prefix="/chat", tags=["Chat & RAG Q&A"])


async def _validate_user_documents(
    document_ids: list[UUID],
    user_id: UUID,
    db: AsyncSession,
) -> list[UUID]:
    unique_ids = list(dict.fromkeys(document_ids))
    rows = (
        await db.execute(
            select(Document.id).where(Document.user_id == user_id, Document.id.in_(unique_ids))
        )
    ).scalars().all()
    if len(rows) != len(unique_ids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or more selected documents were not found.",
        )
    return unique_ids


@router.get("/sessions", response_model=list[ChatSessionOut])
async def list_chat_sessions(
    document_id: UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ChatSessionOut]:
    stmt = (
        select(ChatSession)
        .where(ChatSession.user_id == current_user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(50)
    )
    sessions = (await db.execute(stmt)).scalars().all()
    if document_id is not None:
        target = str(document_id)
        sessions = [s for s in sessions if target in (s.document_ids_json or [])]
    return [ChatSessionOut.model_validate(s) for s in sessions]


@router.post("/sessions", response_model=ChatSessionOut, status_code=status.HTTP_201_CREATED)
async def create_chat_session(
    payload: ChatSessionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatSessionOut:
    valid_ids = await _validate_user_documents(payload.document_ids, current_user.id, db)
    session = ChatSession(
        user_id=current_user.id,
        title=(payload.title or "New conversation").strip()[:255],
        document_ids_json=[str(d) for d in valid_ids],
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return ChatSessionOut.model_validate(session)


@router.get("/sessions/{session_id}", response_model=ChatSessionDetailOut)
async def get_chat_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatSessionDetailOut:
    result = await db.execute(
        select(ChatSession)
        .where(ChatSession.id == session_id, ChatSession.user_id == current_user.id)
        .options(selectinload(ChatSession.messages))
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    return ChatSessionDetailOut.model_validate(session)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(ChatSession).where(
            ChatSession.id == session_id, ChatSession.user_id == current_user.id
        )
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
    await db.delete(session)
    await db.commit()


@router.post("/ask", response_model=ChatAskResponse)
@limiter.limit(get_settings().rate_limit_chat)
async def ask_question(
    request: Request,
    payload: ChatAskRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChatAskResponse:
    valid_ids = await _validate_user_documents(payload.document_ids, current_user.id, db)

    session: ChatSession | None = None
    if payload.session_id is not None:
        res = await db.execute(
            select(ChatSession).where(
                ChatSession.id == payload.session_id,
                ChatSession.user_id == current_user.id,
            )
        )
        session = res.scalar_one_or_none()
        if session is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")
        session.document_ids_json = [str(d) for d in valid_ids]
    else:
        title = payload.question.strip()[:80]
        session = ChatSession(
            user_id=current_user.id,
            title=title,
            document_ids_json=[str(d) for d in valid_ids],
        )
        db.add(session)
        await db.flush()

    try:
        user_msg, assistant_msg, report = await answer_question_with_rag(
            db=db,
            user=current_user,
            question=payload.question,
            document_ids=valid_ids,
            session=session,
            top_k=payload.top_k,
        )
    except Exception as exc:
        msg = str(exc)
        if any(k in msg.upper() for k in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AI provider is temporarily busy or rate-limited. Please retry in a few seconds.",
            ) from exc
        raise

    return ChatAskResponse(
        session_id=session.id,
        user_message=ChatMessageOut.model_validate(user_msg),
        assistant_message=ChatMessageOut.model_validate(assistant_msg),
        verification=report,
    )
