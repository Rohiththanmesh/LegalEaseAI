from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def send_reminder_email(
    to_email: str,
    user_name: str,
    document_name: str,
    deadline_title: str,
    due_date_str: str,
    calculation_note: str | None = None,
    source_quote: str | None = None,
) -> None:
    """Send a deadline reminder email via SMTP (Mailpit in dev)."""
    settings = get_settings()
    msg = EmailMessage()
    msg["Subject"] = f"LegalEaseAI Reminder: {deadline_title} (due {due_date_str})"
    msg["From"] = f"{settings.smtp_from_name} <{settings.smtp_from_email}>"
    msg["To"] = to_email

    calc_line = f"\nCalculation: {calculation_note}" if calculation_note else ""
    quote_line = f'\nSource quote: "{source_quote}"' if source_quote else ""

    plain = (
        f"Hi {user_name or 'there'},\n\n"
        f"This is a reminder for an upcoming deadline in \"{document_name}\":\n\n"
        f"- Item: {deadline_title}\n"
        f"- Due date: {due_date_str}{calc_line}{quote_line}\n\n"
        f"Open LegalEaseAI to review the exact clause: {settings.frontend_url}/deadlines\n\n"
        f"---\n"
        f"Informational only, not legal advice. Consult a qualified lawyer for important decisions.\n"
    )
    msg.set_content(plain)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_username and settings.smtp_password:
            server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(msg)

    logger.info("Sent deadline reminder email to %s for '%s'", to_email, deadline_title)
