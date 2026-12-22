import asyncio
from unittest.mock import MagicMock
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.main import app
from app.services.auth_service import AuthService, get_auth_service
from app.schemas.auth import RefreshTokenRequest, TokenResponse
from app.schemas.user import UserProfileResponse
from app.models.user import ProfileModel

client = TestClient(app)


def test_refresh_token_endpoint_success():
    """Valida 200 OK usando fake AuthService inyectado por dependency_overrides."""
    class FakeAuthService:
        async def refresh_token(self, payload: RefreshTokenRequest) -> TokenResponse:
            assert payload.refresh_token == "valid_refresh_token"
            return TokenResponse(
                access_token="new_access_token",
                token_type="bearer",
                expires_in=3600,
                refresh_token="new_refresh_token",
                user=UserProfileResponse(
                    id="user-123",
                    email="athlete@mio.app",
                    first_name="Ari",
                    last_name="Atleta",
                    role="athlete",
                ),
            )

    app.dependency_overrides[get_auth_service] = lambda: FakeAuthService()
    try:
        res = client.post("/api/v1/auth/refresh", json={"refresh_token": "valid_refresh_token"})
        assert res.status_code == 200
        data = res.json()
        assert data["access_token"] == "new_access_token"
        assert data["refresh_token"] == "new_refresh_token"
        assert data["token_type"] == "bearer"
        assert data["user"]["email"] == "athlete@mio.app"
    finally:
        app.dependency_overrides.clear()


def test_refresh_token_endpoint_invalid_token():
    """Valida 401 Unauthorized ante un refresh_token inválido."""
    mock_auth_repo = MagicMock()
    mock_auth_repo.refresh_session.side_effect = RuntimeError("expired")
    service = AuthService(auth_repo=mock_auth_repo, user_repo=MagicMock())
    app.dependency_overrides[get_auth_service] = lambda: service
    try:
        res = client.post("/api/v1/auth/refresh", json={"refresh_token": "invalid_token"})
        assert res.status_code == 401
        assert "inválido" in res.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


def test_refresh_token_endpoint_validation_empty():
    """Valida 422 Unprocessable Entity si el token está vacío o solo contiene espacios."""
    res = client.post("/api/v1/auth/refresh", json={"refresh_token": "   "})
    assert res.status_code == 422


def test_refresh_token_endpoint_missing_payload():
    """Valida 422 Unprocessable Entity si falta el payload requerido."""
    res = client.post("/api/v1/auth/refresh", json={})
    assert res.status_code == 422


def test_auth_service_refresh_token_supabase_success():
    """Prueba unitaria de AuthService con Supabase simulado exitoso."""
    mock_auth_repo = MagicMock()
    mock_user_repo = MagicMock()

    mock_session = MagicMock()
    mock_session.access_token = "new_sb_access_token"
    mock_session.refresh_token = "new_sb_refresh_token"
    mock_session.expires_in = 3600

    mock_user = MagicMock()
    mock_user.id = "sb-user-uuid"

    mock_response = MagicMock()
    mock_response.session = mock_session
    mock_response.user = mock_user
    mock_auth_repo.refresh_session.return_value = mock_response

    mock_user_repo.get_profile_by_id.return_value = ProfileModel(
        id="sb-user-uuid",
        email="supabase@mio.app",
        first_name="Supabase",
        last_name="User",
        role="coach",
        profile_image_url=None,
    )

    service = AuthService(auth_repo=mock_auth_repo, user_repo=mock_user_repo)
    result = asyncio.run(service.refresh_token(RefreshTokenRequest(refresh_token="valid_sb_token")))

    assert result.access_token == "new_sb_access_token"
    assert result.refresh_token == "new_sb_refresh_token"
    assert result.user.email == "supabase@mio.app"
    mock_auth_repo.refresh_session.assert_called_once_with("valid_sb_token")


def test_auth_service_refresh_token_supabase_failure():
    """Prueba unitaria de AuthService cuando Supabase rechaza el refresh_token."""
    mock_auth_repo = MagicMock()
    mock_auth_repo.refresh_session.side_effect = Exception("Supabase Auth token expired")

    service = AuthService(auth_repo=mock_auth_repo, user_repo=MagicMock())
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(service.refresh_token(RefreshTokenRequest(refresh_token="expired_token")))

    assert exc_info.value.status_code == 401
