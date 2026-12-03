"""Optional e-mail for password resets (SMTP with STARTTLS). Never logs addresses or tokens."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from quantara.core.config import Settings

log = logging.getLogger(__name__)


def mail_configured(settings: Settings) -> bool:
    return bool(settings.smtp_host and settings.smtp_from)


def send_reset_email(settings: Settings, to: str, link: str) -> bool:
    """Send the reset link. Returns False (and logs only the failure type) if sending fails."""
    if not mail_configured(settings):
        return False
    msg = EmailMessage()
    msg["Subject"] = "Reset your Quantara password"
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg.set_content(
        "Someone asked to reset the password of your Quantara account.\n\n"
        f"Open this link within one hour to choose a new password:\n{link}\n\n"
        "If this was not you, ignore this message; your password stays the same."
    )
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
            s.starttls()
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            s.send_message(msg)
    except (OSError, smtplib.SMTPException) as e:
        log.warning("reset_email_failed", extra={"error": type(e).__name__})
        return False
    return True
