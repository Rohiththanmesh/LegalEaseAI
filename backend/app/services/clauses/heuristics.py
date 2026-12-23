from __future__ import annotations

import re

from app.db.models import ClauseTag

# Ordered keyword rules used for fast baseline tagging and fallback classification
_TAG_KEYWORDS: list[tuple[ClauseTag, tuple[str, ...]]] = [
    (ClauseTag.INDEMNITY, ("indemnif", "hold harmless", "defend against claims")),
    (ClauseTag.LIABILITY, ("limitation of liability", "consequential damages", "aggregate liability", "liable for")),
    (ClauseTag.NON_COMPETE, ("non-compete", "noncompete", "non-solicit", "solicit employees", "competing business")),
    (ClauseTag.FORCE_MAJEURE, ("force majeure", "act of god", "beyond reasonable control")),
    (ClauseTag.DISPUTE_RESOLUTION, ("arbitrat", "mediat", "dispute resolution", "jurisdiction of the courts", "jury trial")),
    (ClauseTag.GOVERNING_LAW, ("governing law", "governed by the laws", "choice of law", "laws of the state")),
    (ClauseTag.IP, ("intellectual property", "copyright", "patent", "trademark", "license grant", "work made for hire")),
    (ClauseTag.CONFIDENTIALITY, ("confidential", "non-disclosure", "proprietary information", "trade secret")),
    (ClauseTag.RENEWAL, ("auto-renew", "automatic renewal", "renewal term", "evergreen", "renew automatically")),
    (ClauseTag.TERMINATION, ("terminat", "notice of termination", "cancel this agreement", "material breach")),
    (ClauseTag.PAYMENT, ("payment", "invoice", "fee", "compensation", "late charge", "interest rate", "net 30", "net 60")),
    (ClauseTag.TERM, ("effective date", "initial term", "term of this agreement", "expiration date", "duration")),
    (ClauseTag.PARTIES, ("this agreement is entered into", "between ", "hereinafter referred to as", "preamble")),
]

_AMBIGUOUS_PHRASES_RE = re.compile(
    r"\b(reasonable(?:ly)?|sole discretion|promptly|material(?:ly)?|best efforts|"
    r"commercially reasonable|from time to time|as soon as practicable|substantially)\b",
    re.IGNORECASE,
)

_JURISDICTION_RE = re.compile(
    r"\b(non-compete|arbitrat|liquidated damages|indemnif|waiver of jury|class action|"
    r"governing law|exclusive jurisdiction|at-will|statutory)\b",
    re.IGNORECASE,
)


def classify_clause_heuristic(heading: str | None, text: str) -> ClauseTag:
    haystack = f"{heading or ''}\n{text}".lower()
    for tag, keywords in _TAG_KEYWORDS:
        if any(kw in haystack for kw in keywords):
            return tag
    return ClauseTag.OTHER


def detect_ambiguity_and_jurisdiction(text: str) -> tuple[bool, bool, str | None]:
    amb_matches = sorted({m.group(0).lower() for m in _AMBIGUOUS_PHRASES_RE.finditer(text)})
    jur_matches = sorted({m.group(0).lower() for m in _JURISDICTION_RE.finditer(text)})
    is_amb = len(amb_matches) > 0
    is_jur = len(jur_matches) > 0

    notes: list[str] = []
    if amb_matches:
        notes.append(f"Open-ended wording detected: {', '.join(amb_matches[:4])}.")
    if jur_matches:
        notes.append(
            f"Enforceability may depend on local law ({', '.join(jur_matches[:3])})."
        )
    return is_amb, is_jur, (" ".join(notes) if notes else None)
