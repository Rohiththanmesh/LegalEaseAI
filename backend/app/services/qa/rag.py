from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog, ChatMessage, ChatSession, Document, User
from app.schemas.phase3 import LLMQAResponse, VerificationReportOut
from app.services.llm.factory import get_llm_provider, is_llm_configured
from app.services.pii import redact_pii, restore_pii
from app.services.qa.prompts import LEGAL_DISCLAIMER, NOT_FOUND_MESSAGE, QA_SYSTEM_PROMPT
from app.services.qa.verifier import verify_qa_response
from app.services.retrieval.hybrid import hybrid_retrieve

logger = logging.getLogger(__name__)


async def answer_question_with_rag(
    db: AsyncSession,
    user: User,
    question: str,
    document_ids: list[UUID],
    session: ChatSession,
    top_k: int = 6,
) -> tuple[ChatMessage, ChatMessage, VerificationReportOut]:
    """Run hybrid retrieval -> PII redact -> strict JSON LLM -> deterministic verify -> audit."""
    # Check PII preference across selected documents (true if any doc has it enabled)
    docs_result = await db.execute(
        select(Document).where(Document.user_id == user.id, Document.id.in_(document_ids))
    )
    docs = docs_result.scalars().all()
    use_pii_redaction = any(d.pii_redaction_enabled for d in docs) if docs else user.pii_redaction_default

    # Store user message
    user_msg = ChatMessage(
        session_id=session.id,
        role="user",
        content=question.strip(),
        not_found=False,
        citations_json=[],
        flags_json=[],
    )
    db.add(user_msg)
    await db.flush()

    retrieved = await hybrid_retrieve(
        db=db,
        user_id=user.id,
        document_ids=document_ids,
        query=question,
        top_k=top_k,
    )

    # For metadata/parties/date overview questions, ensure the opening chunk(s) are in context
    q_low = question.lower()
    if any(kw in q_low for kw in ("who are the parties", "parties", "between", "effective date", "entered into", "summary", "overview")):
        from app.db.models import Chunk, Clause
        from app.services.retrieval.hybrid import RetrievedChunk

        existing_ids = {r.chunk_id for r in retrieved}
        opening_rows = (
            await db.execute(
                select(Chunk, Document, Clause)
                .join(Document, Chunk.document_id == Document.id)
                .outerjoin(Clause, Chunk.clause_id == Clause.id)
                .where(
                    Document.user_id == user.id,
                    Chunk.document_id.in_(document_ids),
                    Chunk.chunk_index <= 6,
                )
                .order_by(Chunk.chunk_index.asc())
            )
        ).all()
        for chunk, doc, clause in opening_rows:
            cid = str(chunk.id)
            if cid not in existing_ids:
                retrieved.insert(
                    0,
                    RetrievedChunk(
                        chunk_id=cid,
                        document_id=str(doc.id),
                        document_name=doc.filename,
                        clause_id=str(clause.id) if clause else None,
                        clause_number=clause.clause_number if clause else None,
                        clause_heading=clause.heading if clause else None,
                        is_ambiguous=bool(clause.is_ambiguous) if clause else False,
                        is_jurisdiction_dependent=bool(clause.is_jurisdiction_dependent) if clause else False,
                        page_start=chunk.page_start,
                        page_end=chunk.page_end,
                        content=chunk.content,
                        bboxes=chunk.bboxes_json or [],
                        low_confidence_pages=list(doc.low_confidence_pages or []),
                        ocr_confidence=doc.ocr_confidence,
                    ),
                )
                existing_ids.add(cid)

    retrieved_ids = [r.chunk_id for r in retrieved]

    if not retrieved:
        assistant_msg = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=NOT_FOUND_MESSAGE,
            confidence=0.0,
            not_found=True,
            citations_json=[],
            flags_json=["not_found", "no_indexed_chunks"],
            structured_response_json={"disclaimer": LEGAL_DISCLAIMER, "dropped_claims": []},
        )
        db.add(assistant_msg)
        db.add(
            AuditLog(
                user_id=user.id,
                action="qa.query",
                resource_type="chat_session",
                resource_id=str(session.id),
                query_text=question,
                retrieved_chunk_ids_json=[],
                verification_json={"not_found": True, "reason": "no_indexed_chunks"},
            )
        )
        await db.commit()
        await db.refresh(user_msg)
        await db.refresh(assistant_msg)
        report = VerificationReportOut(
            verified_claim_count=0,
            dropped_claim_count=0,
            raw_llm_confidence=0.0,
            calibrated_confidence=0.0,
            dropped_claims=[],
            flags=["not_found", "no_indexed_chunks"],
            disclaimer=LEGAL_DISCLAIMER,
        )
        return user_msg, assistant_msg, report

    if not is_llm_configured():
        assistant_msg = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=(
                "No LLM API key is configured yet. Set GEMINI_API_KEY (or OpenAI / Anthropic) "
                "in your .env file to enable grounded Q&A."
            ),
            confidence=0.0,
            not_found=True,
            citations_json=[],
            flags_json=["llm_unconfigured"],
            structured_response_json={"disclaimer": LEGAL_DISCLAIMER, "dropped_claims": []},
        )
        db.add(assistant_msg)
        await db.commit()
        await db.refresh(user_msg)
        await db.refresh(assistant_msg)
        report = VerificationReportOut(
            verified_claim_count=0,
            dropped_claim_count=0,
            raw_llm_confidence=0.0,
            calibrated_confidence=0.0,
            dropped_claims=[],
            flags=["llm_unconfigured"],
            disclaimer=LEGAL_DISCLAIMER,
        )
        return user_msg, assistant_msg, report

    # Build grounded context block (with optional reversible PII redaction)
    chunk_lookup: dict[str, dict[str, Any]] = {}
    context_blocks: list[str] = []
    combined_token_map: dict[str, str] = {}

    for rec in retrieved:
        raw_content = rec.content
        if use_pii_redaction:
            red = redact_pii(raw_content)
            content_for_llm = red.redacted_text
            combined_token_map.update(red.token_map)
        else:
            content_for_llm = raw_content

        chunk_lookup[rec.chunk_id] = {
            "chunk_id": rec.chunk_id,
            "document_id": rec.document_id,
            "document_name": rec.document_name,
            "clause_id": rec.clause_id,
            "clause_number": rec.clause_number,
            "clause_heading": rec.clause_heading,
            "page_start": rec.page_start,
            "page_end": rec.page_end,
            "content": raw_content,
            "bboxes": rec.bboxes,
            "low_confidence_pages": rec.low_confidence_pages,
            "is_ambiguous": rec.is_ambiguous,
            "is_jurisdiction_dependent": rec.is_jurisdiction_dependent,
        }
        context_blocks.append(
            f"[chunk_id={rec.chunk_id} | doc={rec.document_name} | "
            f"page={rec.page_start} | clause={rec.clause_number or 'N/A'}]\n{content_for_llm}"
        )

    question_for_llm = redact_pii(question).redacted_text if use_pii_redaction else question
    user_prompt = (
        "CONTEXT (Retrieved contract clauses):\n\n"
        + "\n\n---\n\n".join(context_blocks)
        + f"\n\nQUESTION:\n{question_for_llm}"
    )

    llm = get_llm_provider()
    llm_output = await llm.generate_json(
        system_prompt=QA_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema_model=LLMQAResponse,
        temperature=0.0,
    )

    # Restore redacted PII placeholders before verifying quotes against original source chunks
    if combined_token_map:
        llm_output.answer = restore_pii(llm_output.answer, combined_token_map)
        for claim in llm_output.claims:
            claim.text = restore_pii(claim.text, combined_token_map)
            claim.quote = restore_pii(claim.quote, combined_token_map)

    verification = verify_qa_response(llm_output, chunk_lookup)

    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=verification.final_answer,
        confidence=verification.calibrated_confidence,
        not_found=verification.not_found,
        citations_json=verification.citations,
        flags_json=verification.flags,
        structured_response_json={
            "disclaimer": verification.disclaimer,
            "raw_llm_confidence": verification.raw_llm_confidence,
            "calibrated_confidence": verification.calibrated_confidence,
            "dropped_claims": verification.dropped_claims,
            "provider": llm.name,
        },
    )
    db.add(assistant_msg)
    db.add(
        AuditLog(
            user_id=user.id,
            action="qa.query",
            resource_type="chat_session",
            resource_id=str(session.id),
            query_text=question,
            retrieved_chunk_ids_json=retrieved_ids,
            verification_json=verification.to_audit_dict(),
            metadata_json={"llm_provider": llm.name, "pii_redaction": use_pii_redaction},
        )
    )
    await db.commit()
    await db.refresh(user_msg)
    await db.refresh(assistant_msg)

    report = VerificationReportOut(
        verified_claim_count=len(verification.citations),
        dropped_claim_count=len(verification.dropped_claims),
        raw_llm_confidence=verification.raw_llm_confidence,
        calibrated_confidence=verification.calibrated_confidence,
        dropped_claims=verification.dropped_claims,
        flags=verification.flags,
        disclaimer=verification.disclaimer,
    )
    return user_msg, assistant_msg, report
