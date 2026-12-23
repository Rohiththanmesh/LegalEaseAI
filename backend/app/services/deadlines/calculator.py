from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

try:
    from dateutil import parser as dateutil_parser
    from dateutil.relativedelta import relativedelta
except ImportError:  # pragma: no cover - fallback for lightweight host tests
    dateutil_parser = None  # type: ignore[assignment]
    relativedelta = None  # type: ignore[assignment]

_RELATIVE_RE = re.compile(
    r"(?P<amount>\d+|one|two|three|four|five|six|seven|ten|fourteen|fifteen|thirty|forty[- ]five|sixty|ninety)\s+"
    r"(?P<unit>business\s+days?|working\s+days?|calendar\s+days?|days?|weeks?|months?|years?)\s+"
    r"(?P<direction>after|following|from|prior\s+to|before)\b",
    re.IGNORECASE,
)

_WORD_NUMBERS: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "ten": 10,
    "fourteen": 14,
    "fifteen": 15,
    "thirty": 30,
    "forty-five": 45,
    "forty five": 45,
    "sixty": 60,
    "ninety": 90,
}

_MONTH_DATE_RE = re.compile(
    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December|"
    r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}\b",
    re.IGNORECASE,
)
_ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")


@dataclass
class DateCalculationResult:
    due_date: date | None
    calculation_explanation: str


def _parse_amount(raw: str) -> int | None:
    cleaned = raw.strip().lower()
    if cleaned.isdigit():
        return int(cleaned)
    return _WORD_NUMBERS.get(cleaned)


def add_business_days(start: date, business_days: int) -> date:
    """Add (or subtract) weekdays skipping Saturday and Sunday."""
    if business_days == 0:
        return start
    step = 1 if business_days > 0 else -1
    remaining = abs(business_days)
    current = start
    while remaining > 0:
        current += timedelta(days=step)
        if current.weekday() < 5:  # Mon..Fri
            remaining -= 1
    return current


def _add_months_fallback(start: date, months: int) -> date:
    import calendar

    total_months = (start.month - 1) + months
    year = start.year + total_months // 12
    month = (total_months % 12) + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def parse_explicit_date(text: str | None) -> date | None:
    """Parse an explicit date string into a `date` object if possible."""
    if not text:
        return None
    iso_match = _ISO_DATE_RE.search(text)
    if iso_match:
        try:
            return date.fromisoformat(iso_match.group(1))
        except ValueError:
            pass

    month_match = _MONTH_DATE_RE.search(text)
    candidate = month_match.group(0) if month_match else text.strip()
    if dateutil_parser is not None:
        try:
            return dateutil_parser.parse(candidate, fuzzy=True).date()
        except Exception:
            return None
    return None


def compute_relative_date(
    expression: str,
    anchor_date: date | None,
    anchor_label: str = "Anchor Date",
) -> DateCalculationResult:
    """Compute an absolute due date from a relative expression and show the exact math.

    Examples:
      - "30 days after signing" with anchor 2026-12-01 -> 2026-12-31
      - "60 days prior to expiration" with anchor 2027-12-01 -> 2027-10-02
      - "10 business days after receipt" -> skips weekends
    """
    match = _RELATIVE_RE.search(expression or "")
    if not match:
        parsed = parse_explicit_date(expression)
        if parsed is not None:
            return DateCalculationResult(
                due_date=parsed,
                calculation_explanation=f"Explicit date extracted: {parsed.isoformat()}",
            )
        return DateCalculationResult(
            due_date=None,
            calculation_explanation=f"Relative term '{expression}' could not be parsed automatically.",
        )

    amount = _parse_amount(match.group("amount"))
    unit = re.sub(r"\s+", " ", match.group("unit").strip().lower())
    direction_raw = match.group("direction").strip().lower()
    is_before = direction_raw.startswith("prior") or direction_raw == "before"
    sign = -1 if is_before else 1
    op_symbol = "-" if is_before else "+"

    if amount is None:
        return DateCalculationResult(
            due_date=None,
            calculation_explanation=f"Unrecognized duration in '{expression}'.",
        )

    if anchor_date is None:
        return DateCalculationResult(
            due_date=None,
            calculation_explanation=(
                f"Needs {anchor_label} to compute: {anchor_label} {op_symbol} {amount} {unit}"
            ),
        )

    if "business" in unit or "working" in unit:
        computed = add_business_days(anchor_date, sign * amount)
        unit_desc = f"{amount} business day(s)"
    elif "week" in unit:
        computed = anchor_date + timedelta(days=sign * amount * 7)
        unit_desc = f"{amount} week(s) ({amount * 7} calendar days)"
    elif "month" in unit:
        if relativedelta is not None:
            computed = anchor_date + relativedelta(months=sign * amount)
        else:
            computed = _add_months_fallback(anchor_date, sign * amount)
        unit_desc = f"{amount} month(s)"
    elif "year" in unit:
        if relativedelta is not None:
            computed = anchor_date + relativedelta(years=sign * amount)
        else:
            computed = _add_months_fallback(anchor_date, sign * amount * 12)
        unit_desc = f"{amount} year(s)"
    else:
        computed = anchor_date + timedelta(days=sign * amount)
        unit_desc = f"{amount} calendar day(s)"

    explanation = (
        f"{anchor_label} ({anchor_date.isoformat()}) {op_symbol} {unit_desc} = {computed.isoformat()}"
    )
    return DateCalculationResult(due_date=computed, calculation_explanation=explanation)
