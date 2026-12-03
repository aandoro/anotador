import httpx
import pytest

from app.core.config import settings
from app.utils import email_sender


class FakeResponse:
    def __init__(self, status_code, text=""):
        self.status_code = status_code
        self.text = text
        self.is_error = status_code >= 400


def configure_resend(monkeypatch):
    monkeypatch.setattr(settings, "RESEND_API_KEY", "re_test_secret")
    monkeypatch.setattr(settings, "RESEND_FROM_EMAIL", "ForgiaLab <noreply@example.test>")
    monkeypatch.setattr(
        settings, "FRONTEND_AUTH_CALLBACK_URL", "https://app.example.test/auth"
    )


def test_sends_mail_using_resend_http_api(monkeypatch):
    configure_resend(monkeypatch)
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return FakeResponse(200)

    monkeypatch.setattr(email_sender.httpx, "post", fake_post)
    email_sender.send_action_email(
        "athlete@example.test",
        "Invitation",
        "Click the link",
    )

    url, request = calls[0]
    assert url == "https://api.resend.com/emails"
    assert request["headers"]["Authorization"] == "Bearer re_test_secret"
    assert request["json"]["from"] == "ForgiaLab <noreply@example.test>"
    assert "ForgiaLab" in request["json"]["html"]
    assert request["json"]["to"] == ["athlete@example.test"]
    assert request["json"]["subject"] == "Invitation"
    assert request["json"]["text"] == "Click the link"
    assert "<!doctype html>" in request["json"]["html"]
    assert "Click the link" in request["json"]["html"]


def test_action_email_escapes_cta_url_and_includes_plain_text_link(monkeypatch):
    configure_resend(monkeypatch)
    calls = []
    monkeypatch.setattr(
        email_sender.httpx,
        "post",
        lambda url, **kwargs: calls.append((url, kwargs)) or FakeResponse(200),
    )
    email_sender.send_action_email(
        "athlete@example.test",
        "Invitation",
        "Accept your invitation",
        "https://app.example.test/auth?token=a&other=b",
        "Accept invitation",
    )

    payload = calls[0][1]["json"]
    assert 'href="https://app.example.test/auth?token=a&amp;other=b"' in payload["html"]
    assert "Accept invitation: https://app.example.test/auth?token=a&other=b" in payload["text"]


def test_missing_resend_configuration_fails_loudly(monkeypatch):
    configure_resend(monkeypatch)
    monkeypatch.setattr(settings, "RESEND_API_KEY", "")

    with pytest.raises(RuntimeError, match="RESEND_API_KEY"):
        email_sender.send_action_email(
            "athlete@example.test", "Invitation", "Click the link"
        )


def test_resend_api_errors_are_reported(monkeypatch):
    configure_resend(monkeypatch)
    monkeypatch.setattr(
        email_sender.httpx,
        "post",
        lambda *_args, **_kwargs: FakeResponse(
            422, '{"message":"domain not verified"}'
        ),
    )

    with pytest.raises(RuntimeError, match="HTTP 422"):
        email_sender.send_action_email(
            "athlete@example.test", "Invitation", "Click the link"
        )


def test_resend_network_timeout_is_not_reported_as_success(monkeypatch):
    configure_resend(monkeypatch)

    def timeout(*_args, **_kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(email_sender.httpx, "post", timeout)
    with pytest.raises(httpx.TimeoutException):
        email_sender.send_action_email(
            "athlete@example.test", "Invitation", "Click the link"
        )
