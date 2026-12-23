from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Legal clause heading patterns ordered by specificity
_PATTERNS: list[re.Pattern[str]] = [
    # "ARTICLE I. DEFINITIONS" / "SECTION 4.2 Termination" / "Clause 9: Confidentiality"
    re.compile(
        r"^(?P<num>(?:ARTICLE|SECTION|CLAUSE|SCHEDULE|EXHIBIT|APPENDIX)\s+[A-Z0-9IVXLCDM]+(?:\.[0-9]+)*)"
        r"(?:\s*[\.:\-\u2013\u2014]\s*|\s+)(?P<heading>[A-Z][^\n]{1,120})?$",
        re.IGNORECASE,
    ),
    # "1.2.3 Payment Terms" or "4. Termination."
    re.compile(
        r"^(?P<num>\d+(?:\.\d+){0,3})\.?\s+(?P<heading>[A-Z][A-Za-z0-9 ,&'()/\-\u2013]{2,110})\.?$"
    ),
    # "(a) Notices." or "(ii) Remedies" when standalone/short
    re.compile(
        r"^(?P<num>\([a-zivx]{1,4}\))\s+(?P<heading>[A-Z][A-Za-z0-9 ,&'()/\-]{2,80})[:\.]?$"
    ),
]


@dataclass
class SegmentedClause:
    order_index: int
    clause_number: str | None
    heading: str | None
    original_text: str
    page_start: int
    page_end: int
    bboxes: list[dict[str, Any]] = field(default_factory=list)


def _match_heading(text: str, is_heading_hint: bool = False) -> tuple[bool, str | None, str | None]:
    stripped = text.strip()
    if not stripped or len(stripped) > 150:
        return False, None, None

    # Ignore plain sentence lines that end with a period and are long
    word_count = len(stripped.split())
    if word_count > 16 and not is_heading_hint:
        return False, None, None

    for pattern in _PATTERNS:
        m = pattern.match(stripped)
        if m:
            num = m.group("num").strip()
            heading = (m.group("heading") or "").strip(" .:-") or None
            # Reject "1. The parties agree that..." prose lines (too many lowercase words)
            if heading and len(heading.split()) > 10 and not is_heading_hint:
                continue
            return True, num, heading

    # Fallback: short ALL-CAPS heading or font-based heading span
    if is_heading_hint and 2 <= len(stripped) <= 100:
        return True, None, stripped.rstrip(" .:-")
    if stripped.isupper() and 4 <= len(stripped) <= 70 and word_count <= 9 and any(c.isalpha() for c in stripped):
        return True, None, stripped.title()

    return False, None, None


def _compute_page_union_bboxes(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group line spans by page into clean union bounding boxes for PDF highlighting."""
    by_page: dict[int, list[dict[str, Any]]] = {}
    for line in lines:
        p = int(line["page"])
        by_page.setdefault(p, []).append(line)

    result: list[dict[str, Any]] = []
    for page_num in sorted(by_page):
        items = by_page[page_num]
        # Cluster vertically adjacent lines so multi-column/gap blocks stay accurate
        x0 = min(float(it["x0"]) for it in items)
        y0 = min(float(it["y0"]) for it in items)
        x1 = max(float(it["x1"]) for it in items)
        y1 = max(float(it["y1"]) for it in items)
        result.append(
            {
                "page": page_num,
                "x0": round(max(0.0, x0), 5),
                "y0": round(max(0.0, y0), 5),
                "x1": round(min(1.0, x1), 5),
                "y1": round(min(1.0, y1), 5),
            }
        )
    return result


def segment_pages_into_clauses(pages: list[dict[str, Any]]) -> list[SegmentedClause]:
    """Segment extracted document pages (with spans_json) into structured clauses.

    Each item in `pages` expects keys: `page_number`, `text`, `spans_json`.
    """
    stream: list[dict[str, Any]] = []
    for page in sorted(pages, key=lambda p: int(p["page_number"])):
        pnum = int(page["page_number"])
        spans = page.get("spans_json") or []
        if spans:
            for sp in spans:
                txt = str(sp.get("text", "")).strip()
                if not txt:
                    continue
                stream.append(
                    {
                        "page": pnum,
                        "text": txt,
                        "x0": float(sp.get("x0", 0.05)),
                        "y0": float(sp.get("y0", 0.05)),
                        "x1": float(sp.get("x1", 0.95)),
                        "y1": float(sp.get("y1", 0.95)),
                        "is_heading": bool(sp.get("is_heading", False)),
                    }
                )
        else:
            raw_lines = [ln.strip() for ln in str(page.get("text", "")).split("\n") if ln.strip()]
            total = max(len(raw_lines), 1)
            for idx, txt in enumerate(raw_lines):
                y0 = 0.06 + (idx / total) * 0.88
                stream.append(
                    {
                        "page": pnum,
                        "text": txt,
                        "x0": 0.06,
                        "y0": y0,
                        "x1": 0.94,
                        "y1": min(0.96, y0 + (0.85 / total)),
                        "is_heading": False,
                    }
                )

    if not stream:
        return []

    clauses: list[SegmentedClause] = []
    current_lines: list[dict[str, Any]] = []
    current_num: str | None = None
    current_heading: str | None = "Preamble"

    def flush() -> None:
        if not current_lines:
            return
        body = "\n".join(item["text"] for item in current_lines).strip()
        if not body:
            return
        # Skip tiny standalone page-number noise unless it's the only content
        if len(body) < 15 and clauses:
            clauses[-1].original_text += "\n" + body
            clauses[-1].page_end = max(clauses[-1].page_end, int(current_lines[-1]["page"]))
            return
        clauses.append(
            SegmentedClause(
                order_index=len(clauses),
                clause_number=current_num,
                heading=current_heading,
                original_text=body,
                page_start=int(current_lines[0]["page"]),
                page_end=int(current_lines[-1]["page"]),
                bboxes=_compute_page_union_bboxes(current_lines),
            )
        )

    for line in stream:
        matched, num, heading = _match_heading(line["text"], is_heading_hint=line["is_heading"])
        if matched and current_lines:
            flush()
            current_lines = [line]
            current_num = num
            current_heading = heading or num
        elif matched and not current_lines:
            current_lines = [line]
            current_num = num
            current_heading = heading or num
        else:
            current_lines.append(line)

    flush()

    # If a long document had zero detected headings, split by ~2000-char paragraph groups
    if len(clauses) == 1 and len(clauses[0].original_text) > 3000:
        return _fallback_split_long_clause(stream)

    return clauses


def _fallback_split_long_clause(stream: list[dict[str, Any]], max_chars: int = 1800) -> list[SegmentedClause]:
    clauses: list[SegmentedClause] = []
    bucket: list[dict[str, Any]] = []
    chars = 0
    for line in stream:
        if bucket and chars + len(line["text"]) > max_chars:
            clauses.append(
                SegmentedClause(
                    order_index=len(clauses),
                    clause_number=str(len(clauses) + 1),
                    heading=f"Section {len(clauses) + 1}",
                    original_text="\n".join(x["text"] for x in bucket),
                    page_start=int(bucket[0]["page"]),
                    page_end=int(bucket[-1]["page"]),
                    bboxes=_compute_page_union_bboxes(bucket),
                )
            )
            bucket = []
            chars = 0
        bucket.append(line)
        chars += len(line["text"]) + 1

    if bucket:
        clauses.append(
            SegmentedClause(
                order_index=len(clauses),
                clause_number=str(len(clauses) + 1),
                heading=f"Section {len(clauses) + 1}",
                original_text="\n".join(x["text"] for x in bucket),
                page_start=int(bucket[0]["page"]),
                page_end=int(bucket[-1]["page"]),
                bboxes=_compute_page_union_bboxes(bucket),
            )
        )
    return clauses
