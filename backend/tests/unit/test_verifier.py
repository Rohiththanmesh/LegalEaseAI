from __future__ import annotations

from app.schemas.phase3 import LLMClaim, LLMQAResponse
from app.services.qa.prompts import NOT_FOUND_MESSAGE
from app.services.qa.verifier import verify_qa_response

SAMPLE_CHUNKS = {
    "c1": {
        "chunk_id": "c1",
        "document_id": "d1",
        "document_name": "sample_msa.pdf",
        "clause_id": "cl1",
        "clause_number": "4",
        "clause_heading": "Termination",
        "page_start": 2,
        "page_end": 2,
        "bboxes": [],
        "content": "Acme Corp may terminate this Agreement upon 30 days prior written notice. Late fee is $500.",
        "low_confidence_pages": [2],
        "is_ambiguous": True,
        "is_jurisdiction_dependent": False,
    }
}


def test_verified_claim_passes_and_calibrates_confidence() -> None:
    llm_out = LLMQAResponse(
        answer="Acme Corp needs 30 days notice [1].",
        claims=[
            LLMClaim(
                text="Acme Corp may terminate with 30 days notice.",
                source_chunk_ids=["c1"],
                quote="Acme Corp may terminate this Agreement upon 30 days prior written notice.",
            )
        ],
        confidence=0.92,
        not_found=False,
    )
    res = verify_qa_response(llm_out, SAMPLE_CHUNKS)
    assert res.not_found is False
    assert len(res.citations) == 1
    assert "low_ocr_quality" in res.flags
    assert "ambiguous_clause" in res.flags
    assert res.calibrated_confidence < 0.92


def test_hallucinated_number_is_dropped() -> None:
    llm_out = LLMQAResponse(
        answer="Notice is 60 days [1].",
        claims=[
            LLMClaim(
                text="Acme Corp may terminate with 60 days notice.",
                source_chunk_ids=["c1"],
                quote="Acme Corp may terminate this Agreement upon 30 days prior written notice.",
            )
        ],
        confidence=0.9,
        not_found=False,
    )
    res = verify_qa_response(llm_out, SAMPLE_CHUNKS)
    assert res.not_found is True
    assert res.final_answer == NOT_FOUND_MESSAGE
    assert len(res.dropped_claims) == 1


def test_non_verbatim_quote_is_dropped() -> None:
    llm_out = LLMQAResponse(
        answer="Fee is $500 [1].",
        claims=[
            LLMClaim(
                text="Late fee is $500.",
                source_chunk_ids=["c1"],
                quote="This penalty costs five hundred bucks.",
            )
        ],
        confidence=0.85,
        not_found=False,
    )
    res = verify_qa_response(llm_out, SAMPLE_CHUNKS)
    assert res.not_found is True
    assert len(res.dropped_claims) == 1


def test_invented_party_name_is_dropped() -> None:
    llm_out = LLMQAResponse(
        answer="Beta LLC can cancel [1].",
        claims=[
            LLMClaim(
                text="Beta LLC may terminate with 30 days notice.",
                source_chunk_ids=["c1"],
                quote="Acme Corp may terminate this Agreement upon 30 days prior written notice.",
            )
        ],
        confidence=0.8,
        not_found=False,
    )
    res = verify_qa_response(llm_out, SAMPLE_CHUNKS)
    assert res.not_found is True
    assert len(res.dropped_claims) == 1
