import httpx

from app.core.config import settings

RESEND_EMAILS_URL = "https://api.resend.com/emails"


def send_action_email(destination: str, subject: str, body: str) -> None:
    """Deliver an email through the Resend HTTP API."""
    if not settings.RESEND_API_KEY:
        raise RuntimeError("RESEND_API_KEY no está configurado")
    if not settings.RESEND_FROM_EMAIL:
        raise RuntimeError("RESEND_FROM_EMAIL no está configurado")
    if not settings.FRONTEND_AUTH_CALLBACK_URL:
        raise RuntimeError("FRONTEND_AUTH_CALLBACK_URL no está configurado")

    response = httpx.post(
        RESEND_EMAILS_URL,
        headers={
            "Authorization": f"Bearer {settings.RESEND_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "from": settings.RESEND_FROM_EMAIL,
            "to": [destination],
            "subject": subject,
            "text": body,
        },
        timeout=15.0,
    )
    if response.is_error:
        raise RuntimeError(
            f"Resend rechazó el correo (HTTP {response.status_code}): {response.text}"
        )
