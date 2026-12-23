from __future__ import annotations

from app.services.clauses.cross_refs import resolve_cross_references
from app.services.clauses.heuristics import classify_clause_heuristic, detect_ambiguity_and_jurisdiction
from app.services.clauses.segmenter import segment_pages_into_clauses
from app.db.models import ClauseTag


def test_segment_and_resolve_cross_references() -> None:
    pages = [
        {
            "page_number": 1,
            "text": "",
            "spans_json": [
                {"text": "1. Payment Terms", "x0": 0.1, "y0": 0.1, "x1": 0.9, "y1": 0.13, "is_heading": True},
                {"text": "Customer shall pay $1,200 within 30 days, subject to Clause 2.", "x0": 0.1, "y0": 0.14, "x1": 0.9, "y1": 0.19, "is_heading": False},
                {"text": "2. Termination", "x0": 0.1, "y0": 0.25, "x1": 0.9, "y1": 0.28, "is_heading": True},
                {"text": "Either party may terminate with 30 days prior written notice.", "x0": 0.1, "y0": 0.29, "x1": 0.9, "y1": 0.34, "is_heading": False},
            ],
        }
    ]
    clauses = segment_pages_into_clauses(pages)
    assert len(clauses) == 2
    assert clauses[0].clause_number == "1"
    assert clauses[0].bboxes[0]["page"] == 1
    assert clauses[1].clause_number == "2"

    payload = [
        {
            "id": f"c{i}",
            "clause_number": cl.clause_number,
            "heading": cl.heading,
            "original_text": cl.original_text,
            "page_start": cl.page_start,
        }
        for i, cl in enumerate(clauses)
    ]
    refs = resolve_cross_references(payload)
    assert refs["c0"][0]["target_clause_id"] == "c1"
    assert refs["c0"][0]["target_page"] == 1


def test_heuristic_tagging_and_ambiguity_flags() -> None:
    assert classify_clause_heuristic("Indemnification", "Provider shall indemnify and hold harmless Customer.") == ClauseTag.INDEMNITY
    assert classify_clause_heuristic("Governing Law", "Governed by the laws of the State of Delaware.") == ClauseTag.GOVERNING_LAW

    is_amb, is_jur, note = detect_ambiguity_and_jurisdiction(
        "Non-compete applies within a reasonable distance in Company's sole discretion."
    )
    assert is_amb is True
    assert is_jur is True
    assert note is not None
