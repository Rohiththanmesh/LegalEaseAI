from __future__ import annotations

import re
from typing import Any

_REF_RE = re.compile(
    r"\b(?P<kind>Clause|Section|Article|Paragraph|Schedule|Exhibit|Appendix)\s+"
    r"(?P<label>[IVXLCDM]+|\d+(?:\.\d+)*|[A-Z])"
    r"(?P<subref>\([a-z0-9]+\))?\b",
    re.IGNORECASE,
)

_ROMAN_MAP: dict[str, int] = {
    "I": 1,
    "V": 5,
    "X": 10,
    "L": 50,
    "C": 100,
    "D": 500,
    "M": 1000,
}


def _normalize_label(raw: str) -> str:
    cleaned = raw.strip().upper().rstrip(".")
    # Strip leading words like "SECTION " / "CLAUSE "
    cleaned = re.sub(r"^(?:ARTICLE|SECTION|CLAUSE|PARAGRAPH|SCHEDULE|EXHIBIT|APPENDIX)\s+", "", cleaned)
    return cleaned


def _roman_to_int(roman: str) -> int | None:
    if not roman or any(ch not in _ROMAN_MAP for ch in roman):
        return None
    total = 0
    prev = 0
    for ch in reversed(roman):
        val = _ROMAN_MAP[ch]
        if val < prev:
            total -= val
        else:
            total += val
            prev = val
    return total


def resolve_cross_references(clauses: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Resolve internal legal references like 'subject to Clause 9' or 'Section 4.2(b)'.

    Each input clause dict must have keys: `id`, `clause_number`, `heading`, `original_text`, `page_start`.
    Returns mapping: clause_id -> list of resolved cross-reference dicts.
    """
    lookup: dict[str, dict[str, Any]] = {}
    for cl in clauses:
        raw_num = str(cl.get("clause_number") or "").strip()
        if not raw_num:
            continue
        norm = _normalize_label(raw_num)
        lookup[norm] = cl
        # Also allow matching Roman numerals as arabic numbers (e.g. "Article III" -> "3")
        as_int = _roman_to_int(norm)
        if as_int is not None:
            lookup.setdefault(str(as_int), cl)
        # Also allow matching top-level prefix for dotted refs (e.g. "4" -> first "4.x")
        if "." in norm:
            top = norm.split(".")[0]
            lookup.setdefault(top, cl)

    resolved: dict[str, list[dict[str, Any]]] = {}

    for cl in clauses:
        cid = str(cl["id"])
        text = str(cl.get("original_text") or "")
        seen: set[str] = set()
        refs: list[dict[str, Any]] = []

        for match in _REF_RE.finditer(text):
            raw_text = match.group(0)
            label = match.group("label").upper()
            dedupe_key = f"{match.group('kind').lower()}:{label}"
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)

            target = lookup.get(label)
            if target is None:
                as_int = _roman_to_int(label)
                if as_int is not None:
                    target = lookup.get(str(as_int))
            if target is None and "." in label:
                target = lookup.get(label.split(".")[0])

            # Skip self-references to the clause's own number
            if target is not None and str(target["id"]) == cid:
                continue

            refs.append(
                {
                    "raw_text": raw_text,
                    "target_label": label,
                    "target_clause_id": str(target["id"]) if target else None,
                    "target_clause_number": target.get("clause_number") if target else None,
                    "target_heading": target.get("heading") if target else None,
                    "target_page": target.get("page_start") if target else None,
                }
            )

        resolved[cid] = refs

    return resolved
