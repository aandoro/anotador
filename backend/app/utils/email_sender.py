from html import escape
from typing import Optional

import httpx

from app.core.config import settings

RESEND_EMAILS_URL = "https://api.resend.com/emails"


def send_action_email(
    destination: str,
    subject: str,
    body: str,
    action_url: Optional[str] = None,
    action_label: str = "Abrir Mio",
) -> None:
    """Deliver a branded transactional email through the Resend HTTP API."""
    if not settings.RESEND_API_KEY:
        raise RuntimeError("RESEND_API_KEY no está configurado")
    if not settings.RESEND_FROM_EMAIL:
        raise RuntimeError("RESEND_FROM_EMAIL no está configurado")

    paragraphs = "".join(
        f'<p style="margin:0 0 16px;color:#3f4b5b;font-size:16px;'
        f'line-height:1.6">{escape(paragraph)}</p>'
        for paragraph in body.split("\n")
        if paragraph.strip()
    )
    button = ""
    if action_url:
        button = (
            '<p style="margin:28px 0;text-align:center">'
            f'<a href="{escape(action_url, quote=True)}" '
            'style="display:inline-block;padding:14px 28px;border-radius:8px;'
            'background:#315f91;color:#ffffff;text-decoration:none;'
            'font-size:16px;font-weight:600">'
            f"{escape(action_label)}</a></p>"
        )
    html = (
        '<!doctype html><html lang="es"><body style="margin:0;padding:32px 12px;'
        'background:#f3f6fa;font-family:Arial,Helvetica,sans-serif">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0">'
        '<tr><td align="center"><table role="presentation" width="100%" '
        'cellspacing="0" cellpadding="0" style="max-width:560px;background:#ffffff;'
        'border-radius:14px"><tr><td style="padding:36px 36px 28px">'
        '<div style="margin-bottom:28px;color:#315f91;font-size:22px;'
        'font-weight:700;letter-spacing:2px">MIO</div>'
        f'<h1 style="margin:0 0 20px;color:#182538;font-size:24px;'
        f'line-height:1.3">{escape(subject)}</h1>'
        f"{paragraphs}{button}"
        '<p style="margin:24px 0 0;color:#778395;font-size:13px;line-height:1.5">'
        "Si no esperabas este correo, puedes ignorarlo.</p>"
        '</td></tr></table><p style="margin:18px 0 0;color:#8792a1;'
        'font-size:12px">Mio · Gestión de entrenamiento</p>'
        "</td></tr></table></body></html>"
    )
    text = body
    if action_url:
        text = f"{body}\n\n{action_label}: {action_url}"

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
            "text": text,
            "html": html,
        },
        timeout=15.0,
    )
    if response.is_error:
        raise RuntimeError(
            f"Resend rechazó el correo (HTTP {response.status_code}): {response.text}"
        )
