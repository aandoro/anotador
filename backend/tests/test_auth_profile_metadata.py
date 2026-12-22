import asyncio
import importlib
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core import security
from app.core.config import settings
from app.models.user import ProfileModel
from app.schemas.user import UserProfileResponse
from app.utils.auth_profile import (
    email_verified_from_jwt_payload,
    merge_profile_metadata,
    needs_profile_name_hydration,
    profile_fields_from_auth_metadata,
)

auth_repository_module = importlib.import_module("app.repositories.auth_repository")
user_repository_module = importlib.import_module("app.repositories.user_repository")


def _encode_token(payload_extra=None):
    base = {
        "sub": "google-user-id",
        "exp": 2_000_000_000,
        "aud": "authenticated",
        "iss": "https://example.supabase.co/auth/v1",
    }
    if payload_extra:
        base.update(payload_extra)
    return jwt.encode(base, settings.SUPABASE_JWT_SECRET, algorithm="HS256")


def test_extracts_google_name_and_picture():
    fields = profile_fields_from_auth_metadata(
        {
            "full_name": "Adrian N. Andoro",
            "picture": "https://example.test/avatar.png",
        }
    )

    assert fields == {
        "first_name": "Adrian",
        "last_name": "N. Andoro",
        "profile_image_url": "https://example.test/avatar.png",
    }


def test_prefers_structured_name_fields():
    fields = profile_fields_from_auth_metadata(
        {
            "name": "Ignored Full Name",
            "given_name": "Adrian",
            "family_name": "Andoro",
            "avatar_url": "https://example.test/avatar.png",
        }
    )

    assert fields == {
        "first_name": "Adrian",
        "last_name": "Andoro",
        "profile_image_url": "https://example.test/avatar.png",
    }


def test_fills_existing_empty_profile_from_auth_metadata(monkeypatch):
    user_id = "google-user-id"
    auth_user = SimpleNamespace(
        email="adrian@example.com",
        user_metadata={"full_name": "Adrian Andoro", "picture": "https://example.test/avatar.png"},
        email_confirmed_at="2026-12-02T00:00:00Z",
    )
    existing_profile = ProfileModel(
        id=user_id,
        email=auth_user.email,
        first_name="",
        last_name="",
        role="athlete",
    )

    class FakeUserRepository:
        updated_profile = None

        def get_profile_by_id(self, requested_user_id):
            assert requested_user_id == user_id
            return existing_profile

        def upsert_profile(self, profile_data):
            self.updated_profile = ProfileModel(**profile_data)
            return self.updated_profile

    auth_calls = []

    class FakeAuthRepository:
        def get_user_by_id(self, requested_user_id):
            auth_calls.append(requested_user_id)
            assert requested_user_id == user_id
            return SimpleNamespace(user=auth_user)

    user_repository = FakeUserRepository()
    monkeypatch.setattr(
        settings,
        "SUPABASE_JWT_SECRET",
        "test-secret-for-google-profile-mapping-123",
    )
    monkeypatch.setattr(
        settings,
        "SUPABASE_URL",
        "https://example.supabase.co",
    )
    monkeypatch.setattr(
        user_repository_module,
        "get_user_repository",
        lambda: user_repository,
    )
    monkeypatch.setattr(
        auth_repository_module,
        "get_auth_repository",
        lambda: FakeAuthRepository(),
    )
    token = _encode_token()

    profile = asyncio.run(
        security.get_current_user(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        )
    )

    assert profile.first_name == "Adrian"
    assert profile.last_name == "Andoro"
    assert profile.profile_image_url == "https://example.test/avatar.png"
    assert user_repository.updated_profile.first_name == "Adrian"
    assert auth_calls == [user_id]


@pytest.mark.parametrize("last_name", ["", "Andoro"])
def test_profile_with_name_and_no_avatar_does_not_call_auth_or_upsert(monkeypatch, last_name):
    user_id = "google-user-id"
    existing_profile = ProfileModel(
        id=user_id,
        email="adrian@example.com",
        first_name="Adrian",
        last_name=last_name,
        profile_image_url=None,
        role="athlete",
    )
    auth_calls = []
    upsert_calls = []

    class FakeUserRepository:
        def get_profile_by_id(self, _requested_user_id):
            return existing_profile

        def upsert_profile(self, profile_data):
            upsert_calls.append(profile_data)
            return ProfileModel(**profile_data)

    class FakeAuthRepository:
        def get_user_by_id(self, requested_user_id):
            auth_calls.append(requested_user_id)
            raise AssertionError("No debe consultar Auth si el perfil ya tiene first_name real")

    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", "test-secret-for-google-profile-mapping-123")
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setattr(user_repository_module, "get_user_repository", lambda: FakeUserRepository())
    monkeypatch.setattr(auth_repository_module, "get_auth_repository", lambda: FakeAuthRepository())

    token = _encode_token({"user_metadata": {"email_verified": True}})
    profile = asyncio.run(
        security.get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token))
    )

    assert profile.first_name == "Adrian"
    assert profile.last_name == last_name
    assert profile.profile_image_url is None
    assert profile.email_verified is True
    assert auth_calls == []
    assert upsert_calls == []
    assert needs_profile_name_hydration(existing_profile.model_dump()) is False


def test_hydrates_profile_from_jwt_metadata_without_calling_auth(monkeypatch):
    user_id = "google-user-id"
    existing_profile = ProfileModel(
        id=user_id,
        email="adrian@example.com",
        first_name="Usuario",
        last_name="",
        profile_image_url=None,
        role="athlete",
    )
    upsert_calls = []

    class FakeUserRepository:
        def get_profile_by_id(self, _requested_user_id):
            return existing_profile

        def upsert_profile(self, profile_data):
            upsert_calls.append(profile_data)
            return ProfileModel(**profile_data)

    class FailAuthRepository:
        def get_user_by_id(self, _requested_user_id):
            raise AssertionError("No debe llamar Auth cuando JWT user_metadata hidrata first_name")

    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", "test-secret-for-google-profile-mapping-123")
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setattr(user_repository_module, "get_user_repository", lambda: FakeUserRepository())
    monkeypatch.setattr(auth_repository_module, "get_auth_repository", lambda: FailAuthRepository())

    token = _encode_token(
        {
            "user_metadata": {
                "full_name": "Adrian Andoro",
                "picture": "https://example.test/jwt-avatar.png",
            }
        }
    )
    profile = asyncio.run(
        security.get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token))
    )

    assert profile.first_name == "Adrian"
    assert profile.last_name == "Andoro"
    assert profile.profile_image_url == "https://example.test/jwt-avatar.png"
    assert len(upsert_calls) == 1

    unchanged, changed = merge_profile_metadata(
        {"first_name": "Usuario", "last_name": "Uno", "profile_image_url": "https://a.test/1.png"},
        {"first_name": "Usuario"},
    )
    assert changed is False
    assert unchanged["first_name"] == "Usuario"


def test_email_verified_from_jwt_payload_strict_checks():
    assert email_verified_from_jwt_payload({"user_metadata": {"email_verified": "false"}}) is False
    assert email_verified_from_jwt_payload({"user_metadata": {"email_verified": "true"}}) is False
    assert email_verified_from_jwt_payload({"user_metadata": {"email_verified": 1}}) is False
    assert email_verified_from_jwt_payload({"user_metadata": {"email_verified": False}}) is False
    assert email_verified_from_jwt_payload({"user_metadata": {"email_verified": True}}) is True
    assert email_verified_from_jwt_payload({"email_confirmed_at": "   "}) is False
    assert email_verified_from_jwt_payload({"email_confirmed_at": "2026-12-02T00:00:00Z"}) is True
    assert email_verified_from_jwt_payload({"confirmed_at": "2026-12-02T00:00:00Z"}) is True
    assert email_verified_from_jwt_payload({}) is False


def test_require_verified_user_behaviors(monkeypatch):
    current = UserProfileResponse(
        id="user-1",
        email="athlete@example.com",
        first_name="Ari",
        last_name="Athlete",
        role="athlete",
        email_verified=False,
    )

    monkeypatch.setattr(
        auth_repository_module,
        "get_auth_repository",
        lambda: SimpleNamespace(
            get_user_by_id=lambda _uid: SimpleNamespace(
                user=SimpleNamespace(email="athlete@example.com", email_confirmed_at=None, confirmed_at=None)
            )
        ),
    )
    with pytest.raises(HTTPException) as exc_403:
        asyncio.run(security.require_verified_user(current))
    assert exc_403.value.status_code == 403

    monkeypatch.setattr(
        auth_repository_module,
        "get_auth_repository",
        lambda: SimpleNamespace(
            get_user_by_id=lambda _uid: SimpleNamespace(
                user=SimpleNamespace(email="other@example.com", email_confirmed_at="2026-12-02T00:00:00Z")
            )
        ),
    )
    with pytest.raises(HTTPException) as exc_mismatch:
        asyncio.run(security.require_verified_user(current))
    assert exc_mismatch.value.status_code == 403

    def boom(_uid):
        raise RuntimeError("Auth down")

    monkeypatch.setattr(
        auth_repository_module,
        "get_auth_repository",
        lambda: SimpleNamespace(get_user_by_id=boom),
    )
    with pytest.raises(HTTPException) as exc_503:
        asyncio.run(security.require_verified_user(current))
    assert exc_503.value.status_code == 503

    monkeypatch.setattr(
        auth_repository_module,
        "get_auth_repository",
        lambda: SimpleNamespace(
            get_user_by_id=lambda _uid: SimpleNamespace(
                user=SimpleNamespace(
                    email="ATHLETE@example.com",
                    email_confirmed_at="2026-12-02T00:00:00Z",
                    confirmed_at=None,
                )
            )
        ),
    )
    verified = asyncio.run(security.require_verified_user(current))
    assert verified.email_verified is True
