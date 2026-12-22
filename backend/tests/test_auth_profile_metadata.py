import asyncio
import importlib
from types import SimpleNamespace

import jwt
from fastapi.security import HTTPAuthorizationCredentials

from app.core import security
from app.core.config import settings
from app.models.user import ProfileModel
from app.utils.auth_profile import profile_fields_from_auth_metadata

auth_repository_module = importlib.import_module("app.repositories.auth_repository")
user_repository_module = importlib.import_module("app.repositories.user_repository")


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

    class FakeAdmin:
        def get_user_by_id(self, requested_user_id):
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
        security,
        "supabase_admin_client",
        SimpleNamespace(auth=SimpleNamespace(admin=FakeAdmin())),
    )

    monkeypatch.setattr(
        user_repository_module,
        "get_user_repository",
        lambda: user_repository,
    )
    monkeypatch.setattr(
        auth_repository_module,
        "get_auth_repository",
        lambda: SimpleNamespace(get_user_by_id=lambda _: SimpleNamespace(user=auth_user)),
    )
    token = jwt.encode(
        {
            "sub": user_id,
            "exp": 2_000_000_000,
            "aud": "authenticated",
            "iss": "https://example.supabase.co/auth/v1",
        },
        settings.SUPABASE_JWT_SECRET,
        algorithm="HS256",
    )

    profile = asyncio.run(
        security.get_current_user(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        )
    )

    assert profile.first_name == "Adrian"
    assert profile.last_name == "Andoro"
    assert profile.profile_image_url == "https://example.test/avatar.png"
    assert user_repository.updated_profile.first_name == "Adrian"
