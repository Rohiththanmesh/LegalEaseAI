from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Iterable

from icalendar import Alarm, Calendar, Event

from app.db.models import Deadline


def generate_ics_bytes(
    deadlines: Iterable[Deadline],
    reminder_days_before: int = 7,
    calendar_name: str = "LegalEaseAI Deadlines",
) -> bytes:
    """Export deadlines with due dates as a standards-compliant RFC 5545 .ics calendar."""
    cal = Calendar()
    cal.add("prodid", "-//LegalEaseAI//Contract Deadlines//EN")
    cal.add("version", "2.0")
    cal.add("X-WR-CALNAME", calendar_name)

    now = datetime.now(UTC)
    for dl in deadlines:
        if dl.due_date is None:
            continue
        event = Event()
        event.add("uid", f"{dl.id}@legalease.local")
        event.add("dtstamp", now)
        event.add("dtstart", dl.due_date)
        event.add("summary", f"[LegalEaseAI] {dl.title}")

        desc_parts = [dl.description] if dl.description else []
        if dl.calculation_explanation:
            desc_parts.append(f"Calculation: {dl.calculation_explanation}")
        if dl.obligated_party:
            desc_parts.append(f"Obligated party: {dl.obligated_party}")
        if dl.source_quote:
            desc_parts.append(f"Source (p.{dl.source_page or '?'}): \"{dl.source_quote}\"")
        desc_parts.append("Informational only, not legal advice.")
        event.add("description", "\n\n".join(desc_parts))

        if dl.reminder_enabled and reminder_days_before > 0:
            alarm = Alarm()
            alarm.add("action", "DISPLAY")
            alarm.add("description", f"Upcoming contract deadline: {dl.title}")
            alarm.add("trigger", timedelta(days=-reminder_days_before))
            event.add_component(alarm)

        cal.add_component(event)

    return cal.to_ical()
