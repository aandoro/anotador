import ssl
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
    if settings.SMTP_USE_TLS and settings.SMTP_USE_SSL:
        raise RuntimeError("Configura solo uno entre SMTP_USE_TLS y SMTP_USE_SSL")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = destination
    message.set_content(body)

    if settings.SMTP_USE_SSL:
        connection = smtplib.SMTP_SSL(
            settings.SMTP_HOST,
            settings.SMTP_PORT,
            timeout=15,
            context=ssl.create_default_context(),
        )
    else:
        connection = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15)

    with connection as smtp:
        if settings.SMTP_USE_TLS:
            smtp.starttls(context=ssl.create_default_context())
        if settings.SMTP_USERNAME:
            smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        refused = smtp.send_message(message)
        if refused:
            raise smtplib.SMTPRecipientsRefused(refused)
