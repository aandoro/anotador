import asyncio
import time
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.core.security import get_current_user, verify_supabase_jwt
from app.models.user import ProfileModel
from app.schemas.user import UserProfileResponse
from app.services.auth_service import AuthService, get_auth_service
from app.services.user_service import get_user_service

client = TestClient(app)

MOCK_USER = UserProfileResponse(
    id="test-user-uuid-1234",
    email="trainer.test@mio.app",
    first_name="Carlos",
    last_name="Entrenador",
    role="coach",
    profile_image_url=None,
    created_at=None,
    updated_at=None,
)


def test_get_me_unauthorized():
    """Verifica que sin token Bearer devuelva 403 o 401."""
    res = client.get("/api/v1/users/me")
    assert res.status_code in (401, 403)


def test_get_me_with_mock_user():
    """Verifica que con dependencia resuelta se obtenga el perfil."""
    app.dependency_overrides[get_current_user] = lambda: MOCK_USER
    try:
        res = client.get("/api/v1/users/me")
        assert res.status_code == 200
        data = res.json()
        assert data["email"] == "trainer.test@mio.app"
        assert data["role"] == "coach"
    finally:
        app.dependency_overrides.clear()


def test_update_me_rejects_email_mutation():
    """
    REGLA ESTRICTA: Cualquier intento de mutar el 'email' en PUT /me
    debe ser rechazado con 422 Unprocessable Entity debido a extra='forbid'.
    """
    app.dependency_overrides[get_current_user] = lambda: MOCK_USER
    try:
        res = client.put(
            "/api/v1/users/me",
            json={"email": "nuevo.email@hacker.com", "first_name": "Nuevo"},
        )
        assert res.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_jwt_verification_valid_and_expired(monkeypatch):
    """Prueba unitaria de la función de validación estricta de JWT."""
    test_secret = "test-jwt-secret-key-12345678901234567890"
    test_url = "https://example.supabase.co"
    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", test_secret)
    monkeypatch.setattr(settings, "SUPABASE_URL", test_url)

    payload = {
        "sub": "user-uuid-999",
        "exp": int(time.time()) + 3600,
        "aud": "authenticated",
        "iss": f"{test_url}/auth/v1",
    }
    token = jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")
    decoded = verify_supabase_jwt(token)
    assert decoded["sub"] == "user-uuid-999"

    expired_payload = {
        "sub": "user-uuid-999",
        "exp": int(time.time()) - 3600,
        "aud": "authenticated",
        "iss": f"{test_url}/auth/v1",
    }
    expired_token = jwt.encode(expired_payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")
    with pytest.raises(HTTPException) as exc:
        verify_supabase_jwt(expired_token)
    assert exc.value.status_code == 401


def test_login_endpoint_with_fake_auth_service():
    """Verifica que /auth/login delegue en AuthService y retorne tokens y perfil."""
    class FakeAuthRepo:
        def sign_in_with_password(self, email, password):
            assert email == "dev@mio.app"
            assert password == "validpassword"
            return SimpleNamespace(
                user=SimpleNamespace(id="user-1", email=email, user_metadata={}),
                session=SimpleNamespace(
                    access_token="sb_access_token",
                    refresh_token="sb_refresh_token",
                    expires_in=3600,
                ),
            )

    class FakeUserRepo:
        def get_profile_by_id(self, user_id):
            assert user_id == "user-1"
            return ProfileModel(
                id="user-1",
                email="dev@mio.app",
                first_name="Dev",
                last_name="Coach",
                role="coach",
            )

    service = AuthService(auth_repo=FakeAuthRepo(), user_repo=FakeUserRepo())
    app.dependency_overrides[get_auth_service] = lambda: service
    try:
        res = client.post(
            "/api/v1/auth/login",
            json={"email": "dev@mio.app", "password": "validpassword"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["access_token"] == "sb_access_token"
        assert data["refresh_token"] == "sb_refresh_token"
        assert data["user"]["email"] == "dev@mio.app"
        assert data["user"]["first_name"] == "Dev"
    finally:
        app.dependency_overrides.clear()


def test_forgot_password_anti_enumeration(monkeypatch):
    """
    Verifica que /auth/forgot-password responda 200 con mensaje genérico
    aun si falla la entrega de correo en el repositorio.
    """
    class FailingAuthRepo:
        def reset_password_for_email(self, _email, _redirect_to):
            raise RuntimeError("user not found")

    monkeypatch.setattr(
        settings,
        "FRONTEND_RESET_PASSWORD_URL",
        "https://anotador-swart.vercel.app/reset-password",
    )
    service = AuthService(auth_repo=FailingAuthRepo(), user_repo=object())
    app.dependency_overrides[get_auth_service] = lambda: service
    try:
        res = client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "usuario.desconocido@mio.app"},
        )
        assert res.status_code == 200
        data = res.json()
        assert "message" in data
        assert "restablecer tu contraseña" in data["message"]
    finally:
        app.dependency_overrides.clear()


def test_forgot_password_uses_supabase_email_delivery(monkeypatch):
    class FakeAuthRepository:
        def __init__(self):
            self.arguments = None

        def reset_password_for_email(self, email, redirect_to):
            self.arguments = (email, redirect_to)

    auth_repo = FakeAuthRepository()
    monkeypatch.setattr(
        settings,
        "FRONTEND_RESET_PASSWORD_URL",
        "https://anotador-swart.vercel.app/reset-password",
    )
    service = AuthService(auth_repo=auth_repo, user_repo=object())

    response = asyncio.run(service.forgot_password("athlete@example.test"))

    assert auth_repo.arguments == (
        "athlete@example.test",
        "https://anotador-swart.vercel.app/reset-password",
    )
    assert "restablecer tu contraseña" in response.message


def test_update_password_endpoint_requires_authentication_and_uses_current_user():
    unauthenticated = client.put(
        "/api/v1/users/me/password",
        json={"password": "a-secure-password"},
    )
    assert unauthenticated.status_code in (401, 403)

    calls = []

    class FakeUserService:
        async def update_password(self, user_id, payload):
            calls.append((user_id, payload.password))

    app.dependency_overrides[get_current_user] = lambda: MOCK_USER
    app.dependency_overrides[get_user_service] = lambda: FakeUserService()
    try:
        response = client.put(
            "/api/v1/users/me/password",
            json={"password": "a-secure-password"},
        )
        assert response.status_code == 200
        assert calls == [(MOCK_USER.id, "a-secure-password")]
    finally:
        app.dependency_overrides.clear()


def test_reset_password_uses_otp_method_and_validates_password():
    """Verifica restablecimiento vía reset_password_with_otp y validación de contraseña (<8 chars)."""
    calls = []

    class FakeAuthRepo:
        def reset_password_with_otp(self, token, new_password, otp_type="recovery"):
            calls.append((token, new_password, otp_type))

    service = AuthService(auth_repo=FakeAuthRepo(), user_repo=object())
    app.dependency_overrides[get_auth_service] = lambda: service
    try:
        res = client.post(
            "/api/v1/auth/reset-password",
            json={"token": "otp-token-12345", "new_password": "NewSecurePassword123!"},
        )
        assert res.status_code == 200
        assert "exitosa" in res.json()["message"]
        assert calls == [("otp-token-12345", "NewSecurePassword123!", "recovery")]

        res_invalid = client.post(
            "/api/v1/auth/reset-password",
            json={"token": "otp-token-12345", "new_password": "short"},
        )
        assert res_invalid.status_code == 422
    finally:
        app.dependency_overrides.clear()