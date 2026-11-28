import smtplib
from email.message import EmailMessage

from app.core.config import settings


def send_action_email(destination: str, subject: str, body: str) -> None:
    """Deliver a one-use action link through the configured SMTP relay."""
    required = (
        settings.SMTP_HOST,
        settings.SMTP_FROM_EMAIL,
        settings.FRONTEND_AUTH_CALLBACK_URL,
    )
    if not all(required):
        raise RuntimeError("SMTP y FRONTEND_AUTH_CALLBACK_URL deben estar configurados")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = destination
    message.set_content(body)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
        if settings.SMTP_USE_TLS:
            smtp.starttls()
        if settings.SMTP_USERNAME:
            smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        smtp.send_message(message)
