import smtplib

import pytest

from app.core.config import settings
from app.utils import email_sender


class FakeSMTP:
    def __init__(self, *_args, **_kwargs):
        self.message = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def starttls(self, **_kwargs):
        pass

    def login(self, *_args):
        pass

    def send_message(self, message):
        self.message = message
        return {}


def configure_smtp(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.test")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USERNAME", "sender")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "secret")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "sender@example.test")
    monkeypatch.setattr(settings, "SMTP_USE_TLS", True)
    monkeypatch.setattr(settings, "SMTP_USE_SSL", False)
    monkeypatch.setattr(settings, "FRONTEND_AUTH_CALLBACK_URL", "https://app.example.test/auth")


def test_sends_mail_using_configured_starttls_relay(monkeypatch):
    configure_smtp(monkeypatch)
    connection = FakeSMTP()
    monkeypatch.setattr(email_sender.smtplib, "SMTP", lambda *_args, **_kwargs: connection)

    email_sender.send_action_email("athlete@example.test", "Invitation", "Click the link")

    assert connection.message["To"] == "athlete@example.test"
    assert connection.message["Subject"] == "Invitation"


def test_sends_mail_using_implicit_ssl_relay(monkeypatch):
    configure_smtp(monkeypatch)
    monkeypatch.setattr(settings, "SMTP_USE_TLS", False)
    monkeypatch.setattr(settings, "SMTP_USE_SSL", True)
    connection = FakeSMTP()
    monkeypatch.setattr(
        email_sender.smtplib,
        "SMTP_SSL",
        lambda *_args, **_kwargs: connection,
    )

    email_sender.send_action_email("athlete@example.test", "Invitation", "Click the link")

    assert connection.message["To"] == "athlete@example.test"


def test_invalid_smtp_configuration_fails_loudly(monkeypatch):
    configure_smtp(monkeypatch)
    monkeypatch.setattr(settings, "SMTP_USE_SSL", True)

    with pytest.raises(RuntimeError, match="solo uno"):
        email_sender.send_action_email("athlete@example.test", "Invitation", "Click the link")


def test_refused_recipient_is_reported_as_failure(monkeypatch):
    configure_smtp(monkeypatch)

    class RefusingSMTP(FakeSMTP):
        def send_message(self, _message):
            return {"athlete@example.test": (550, b"mailbox unavailable")}

    monkeypatch.setattr(email_sender.smtplib, "SMTP", lambda *_args, **_kwargs: RefusingSMTP())
    with pytest.raises(smtplib.SMTPRecipientsRefused):
        email_sender.send_action_email("athlete@example.test", "Invitation", "Click the link")
