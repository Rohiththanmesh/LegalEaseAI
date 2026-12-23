from __future__ import annotations

from datetime import date

from app.services.deadlines.calculator import add_business_days, compute_relative_date


def test_calendar_days_after_signing() -> None:
    res = compute_relative_date("30 days after signing", date(2026, 12, 1), "Signing Date")
    assert res.due_date == date(2026, 12, 31)
    assert "30 calendar day(s)" in res.calculation_explanation


def test_prior_to_expiration() -> None:
    res = compute_relative_date("60 days prior to expiration", date(2027, 12, 1), "Expiration Date")
    assert res.due_date == date(2027, 10, 2)


def test_business_days_skips_weekends() -> None:
    assert add_business_days(date(2026, 12, 25), 5) == date(2027, 1, 1)


def test_month_end_clamping() -> None:
    res = compute_relative_date("1 month after Effective Date", date(2027, 1, 31), "Effective Date")
    assert res.due_date == date(2027, 2, 28)


def test_missing_anchor_explains_formula() -> None:
    res = compute_relative_date("thirty days after signing", None, "Signing Date")
    assert res.due_date is None
    assert "Needs Signing Date" in res.calculation_explanation
