"""Optional SMTP mailer. With no SMTP_HOST nothing is sent and the caller shows the text instead."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

from .config import get_settings


def configured() -> bool:
    s = get_settings()
    return bool(s.smtp_host and s.smtp_from)


def send(to: str, subject: str, body: str) -> bool:
    """Returns True if sent, False if SMTP is not configured. Raises on SMTP errors."""
    s = get_settings()
    if not configured():
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content(body)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
        smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)
    return True
