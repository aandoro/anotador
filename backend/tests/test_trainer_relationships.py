import asyncio
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import settings
from app.core.security import get_current_user
from app.main import app
from app.models.user import ProfileModel
from app.schemas.auth import UserRegisterRequest
from app.schemas.trainer import AthleteDetailResponse, InvitationCreateRequest, UnlinkRequestResponse
from app.schemas.user import UserProfileResponse
from app.services.auth_service import AuthService, REGISTRATION_PENDING_MESSAGE
from app.services.trainer_service import TrainerService, get_trainer_service


def user(role="coach", email="coach@example.com", user_id="trainer-1", verified=True):
    return UserProfileResponse(
        id=user_id,
        email=email,
        first_name="Sam",
        last_name="Coach",
        role=role,
        email_verified=verified,
    )


class RegistrationAuthRepository:
    def __init__(self):
        self.signup = None

    def sign_up(self, **kwargs):
        self.signup = kwargs
        return SimpleNamespace(
            user=SimpleNamespace(id="new-athlete"),
            session=SimpleNamespace(
                access_token="access",
                refresh_token="refresh",
                expires_in=3600,
            ),
        )

class RegistrationUserRepository:
    def __init__(self):
        self.profile = None

    def get_profile_by_id(self, _user_id):
        return self.profile

    def upsert_profile(self, payload):
        self.profile = ProfileModel(**payload)
        return self.profile


def test_public_registration_does_not_accept_or_assign_client_role():
    for role in ("coach", "trainer"):
        with pytest.raises(Exception):
            UserRegisterRequest(
                email="athlete@example.com",
                password="Password1!",
                first_name="A",
                last_name="B",
                role=role,
            )

    auth_repo = RegistrationAuthRepository()
    user_repo = RegistrationUserRepository()
    payload = UserRegisterRequest(
        email="athlete@example.com",
        password="Password1!",
        first_name="A",
        last_name="B",
    )
    response = asyncio.run(AuthService(auth_repo, user_repo).register(payload))

    assert auth_repo.signup["data"]["role"] == "athlete"
    assert user_repo.profile.role == "athlete"
    assert response.user.role == "athlete"

    auth_repo = RegistrationAuthRepository()
    auth_repo.sign_up = lambda **_kwargs: SimpleNamespace(
        user=SimpleNamespace(id="new-athlete"),
        session=None,
    )
    pending = asyncio.run(
        AuthService(auth_repo, RegistrationUserRepository()).register(payload)
    )
    assert pending.access_token is None
    assert pending.user is None
    assert pending.message == REGISTRATION_PENDING_MESSAGE


class MemoryTrainerRepository:
    def __init__(self):
        self.profile = {
            "id": "athlete-1",
            "email": "athlete@example.com",
            "first_name": "Ari",
            "last_name": "Athlete",
            "role": "athlete",
            "profile_image_url": None,
        }
        self.active = set()
        self.pending = set()
        self.invites = {}
        self.unlink_requests = {}
        self.relationship = {
            "id": "rel-1",
            "trainer_id": "trainer-1",
            "athlete_id": "athlete-1",
            "status": "active",
            "created_at": datetime.now(timezone.utc),
            "ended_at": None,
        }

    def find_athlete_by_email(self, email):
        return self.profile if self.profile["email"] == email else None

    def search_athletes_by_name(self, query):
        query = query.lower()
        return [
            self.profile
        ] if query in self.profile["first_name"].lower() or query in self.profile["last_name"].lower() else []

    def available_athletes(self, profiles):
        return [
            profile
            for profile in profiles
            if profile["id"] not in self.active
            and profile["email"] not in self.pending
        ]

    def has_active_relationship(self, athlete_id):
        return athlete_id in self.active

    def has_coach_relationship(self, coach_id, athlete_id):
        return (
            self.relationship["status"] == "active"
            and self.relationship["trainer_id"] == coach_id
            and self.relationship["athlete_id"] == athlete_id
            and athlete_id in self.active
        )

    def link_athlete_by_code(self, athlete_id, code):
        if code != "MIO-ABCD1234" or athlete_id in self.active:
            raise ValueError("invalid code or already linked")
        self.active.add(athlete_id)
        return {**self.relationship, "athlete_id": athlete_id}

    def has_pending_invitation(self, email):
        return email in self.pending

    def create_invitation(self, row):
        self.invites[row["token_hash"]] = row
        self.pending.add(row["email_normalized"])
        return row

    def cancel_invitation(self, token_hash):
        row = self.invites.pop(token_hash, None)
        if row:
            self.pending.discard(row["email_normalized"])

    def accept_invitation(self, token_hash, athlete_id, email):
        row = self.invites.get(token_hash)
        if not row or row["email_normalized"] != email:
            raise ValueError("invalid")
        if row["status"] == "accepted" and row.get("accepted_athlete_id") == athlete_id:
            return self.relationship
        if athlete_id in self.active:
            raise ValueError("already linked")
        self.active.add(athlete_id)
        row["status"] = "accepted"
        row["accepted_athlete_id"] = athlete_id
        return {**self.relationship, "athlete_id": athlete_id}

    def list_relationships(self, _user_id, _role):
        key = "trainer_id" if _role == "coach" else "athlete_id"
        return (
            [self.relationship]
            if self.relationship["status"] == "active"
            and self.relationship[key] == _user_id
            else []
        )

    def get_profile(self, user_id):
        if user_id == "athlete-1":
            return self.profile
        return {
            "id": user_id,
            "email": "coach@example.com",
            "first_name": "Sam",
            "last_name": "Coach",
            "role": "coach",
        }

    def get_profiles_by_ids(self, user_ids):
        return {uid: self.get_profile(uid) for uid in dict.fromkeys(user_ids)}

    def pending_unlink_relationship_ids(self, relationship_ids):
        ids = set(relationship_ids)
        return {
            row["relationship_id"]
            for row in self.unlink_requests.values()
            if row["status"] == "pending" and row["relationship_id"] in ids
        }

    def get_relationship(self, relationship_id):
        return self.relationship if relationship_id == "rel-1" and self.relationship["status"] == "active" else None

    def create_unlink_request(self, row):
        self.unlink_requests[row["token_hash"]] = row
        return row

    def cancel_unlink_request(self, token_hash):
        self.unlink_requests.pop(token_hash, None)

    def confirm_unlink(self, token_hash, confirmer_id, email):
        row = self.unlink_requests.get(token_hash)
        if not row or row["confirmer_id"] != confirmer_id or row["recipient_email"] != email:
            raise ValueError("invalid confirmation")
        if row["status"] == "confirmed":
            return {**self.relationship, "_already_confirmed": True}
        self.relationship["status"] = "ended"
        self.relationship["ended_at"] = datetime.now(timezone.utc)
        row["status"] = "confirmed"
        return self.relationship

    def end_relationship(self, relationship_id, admin_id):
        if relationship_id != "rel-1":
            return None
        self.relationship["status"] = "ended"
        self.relationship["ended_at"] = datetime.now(timezone.utc)
        self.relationship["ended_by"] = admin_id
        return self.relationship


class MemoryRecordRepository:
    def list_by_user_id(self, _user_id):
        return []

class MemoryAuthRepository:
    def generate_email_action_link(self, _email, _link_type, redirect_to, _user_data=None):
        return redirect_to


def make_service(monkeypatch, repo=None):
    monkeypatch.setattr(settings, "FRONTEND_AUTH_CALLBACK_URL", "https://app.example/callback")
    monkeypatch.setattr("app.services.trainer_service.send_action_email", lambda *args: None)
    return TrainerService(
        repo or MemoryTrainerRepository(),
        MemoryRecordRepository(),
        MemoryAuthRepository(),
    )


def action_token(link):
    return parse_qs(link.split("?", 1)[1])["relationship_token"][0]


def test_search_by_name_returns_only_available_athletes(monkeypatch):
    service = make_service(monkeypatch)
    result = asyncio.run(service.search(user(), "ari"))
    assert result["athletes"][0]["first_name"] == "Ari"
    assert "email" not in result["athletes"][0]

    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.search(user(), "ar"))
    assert exc.value.status_code == 422

    repo = service.repository
    repo.active.add("athlete-1")
    unavailable = asyncio.run(service.search(user(), "ari"))
    assert unavailable["athletes"] == []

    repo.active.clear()
    repo.pending.add("athlete@example.com")
    pending = asyncio.run(service.search(user(), "athlete"))
    assert pending["athletes"] == []


def test_nontrainer_search_and_unrelated_athlete_detail_are_denied(monkeypatch):
    service = make_service(monkeypatch)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.search(user("athlete"), "athlete@example.com"))
    assert exc.value.status_code == 403

    service.repository.active.add("athlete-1")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.get_athlete_detail(user(user_id="trainer-2"), "athlete-1"))
    assert exc.value.status_code == 404


def test_athlete_can_link_by_code_and_other_roles_are_denied(monkeypatch):
    service = make_service(monkeypatch)
    athlete = user("athlete", "athlete@example.com", "athlete-1")
    linked = asyncio.run(service.link_by_code(athlete, " mio-abcd1234 "))
    assert linked.athlete_id == "athlete-1"
    assert "athlete-1" in service.repository.active

    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.link_by_code(user(), "MIO-ABCD1234"))
    assert exc.value.status_code == 403


def test_invitation_token_is_hashed_and_acceptance_requires_verified_exact_email(monkeypatch):
    service = make_service(monkeypatch)
    emails = []
    monkeypatch.setattr(
        "app.services.trainer_service.send_action_email",
        lambda *args: emails.append(args),
    )
    result = asyncio.run(service.invite(user(), "athlete@example.com"))
    assert "Resend aceptó" in result["message"]
    assert len(service.repository.invites) == 1
    token_hash = next(iter(service.repository.invites))
    assert len(token_hash) == 64

    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.accept_invitation(user("athlete", "athlete@example.com", "athlete-1", False), "x" * 64))
    assert exc.value.status_code == 403

    raw_token = action_token(emails[0][3])
    assert "relationship_flow=invite" in emails[0][3]
    assert service._hash_token(raw_token) == token_hash

    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.accept_invitation(user("athlete", "other@example.com", "athlete-1"), raw_token))
    assert exc.value.status_code == 409
    accepted = asyncio.run(
        service.accept_invitation(user("athlete", "athlete@example.com", "athlete-1"), raw_token)
    )
    assert accepted.athlete_id == "athlete-1"
    repeated = asyncio.run(
        service.accept_invitation(user("athlete", "athlete@example.com", "athlete-1"), raw_token)
    )
    assert repeated.id == accepted.id


def test_invitation_can_target_selected_athlete_without_exposing_email(monkeypatch):
    service = make_service(monkeypatch)
    emails = []
    monkeypatch.setattr(
        "app.services.trainer_service.send_action_email",
        lambda *args: emails.append(args),
    )
    result = asyncio.run(
        service.invite(user(), athlete_id="athlete-1")
    )
    assert "aceptó" in result["message"]
    assert emails[0][0] == "athlete@example.com"
    assert InvitationCreateRequest(athlete_id="athlete-1").athlete_id == "athlete-1"
    assert str(InvitationCreateRequest(email="new@example.com").email) == "new@example.com"
    with pytest.raises(ValidationError):
        InvitationCreateRequest()
    with pytest.raises(ValidationError):
        InvitationCreateRequest(email="new@example.com", athlete_id="athlete-1")


def test_failed_resend_delivery_returns_503_and_cancels_pending_invitation(monkeypatch):
    service = make_service(monkeypatch)

    def fail_delivery(*_args):
        raise RuntimeError("Resend API timeout")

    monkeypatch.setattr("app.services.trainer_service.send_action_email", fail_delivery)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.invite(user(), "athlete@example.com"))

    assert exc.value.status_code == 503
    assert service.repository.invites == {}
    assert "athlete@example.com" not in service.repository.pending


def test_unlink_requires_other_party_and_admin_override_is_immediate(monkeypatch):
    service = make_service(monkeypatch)
    emails = []
    monkeypatch.setattr(
        "app.services.trainer_service.send_action_email",
        lambda *args: emails.append(args),
    )
    unlink_res = asyncio.run(service.request_unlink(user(), "rel-1"))
    assert isinstance(unlink_res, UnlinkRequestResponse)
    assert unlink_res.unlink_pending is True
    assert service.repository.relationship["status"] == "active"
    request_token = action_token(emails[0][3])
    with pytest.raises(HTTPException):
        asyncio.run(service.confirm_unlink(user(), "x" * 64))

    athlete = user("athlete", "athlete@example.com", "athlete-1")
    result = asyncio.run(service.confirm_unlink(athlete, request_token))
    assert result["message"] == "Relación finalizada."
    assert service.repository.relationship["status"] == "ended"
    repeated = asyncio.run(service.confirm_unlink(athlete, request_token))
    assert repeated["message"] == "Relación finalizada."

    service.repository.relationship["status"] = "active"
    with pytest.raises(HTTPException):
        asyncio.run(service.admin_unlink(user(), "rel-1"))
    asyncio.run(service.admin_unlink(user("admin"), "rel-1"))
    assert service.repository.relationship["ended_by"] == "trainer-1"


def test_relationship_and_mail_flows_are_versioned_and_configurable():
    migration = (Path(__file__).parents[1] / "supabase/migrations/20261202_coach_routines.sql").read_text()
    schema = (Path(__file__).parents[1] / "supabase/schema_trainer_athletes.sql").read_text()
    assert "uq_trainer_athletes_active_athlete" in schema
    assert "role = 'coach' WHERE role = 'trainer'" in migration
    assert "SET status = 'cancelled'" in migration
    assert "activate_routine_version" in migration
    assert "link_athlete_with_coach_code" in migration
    assert "FOR UPDATE" in schema
    assert "accept_trainer_invitation" in schema
    assert "confirm_trainer_unlink" in schema
    sender_source = (Path(__file__).parents[1] / "app/utils/email_sender.py").read_text()
    assert "RESEND_API_KEY" in sender_source
    assert "<!doctype html>" in sender_source


def test_auth_preserves_each_supported_role_on_login_and_refresh():
    for expected_role in ("athlete", "coach", "admin"):
        user_id = f"user-{expected_role}"
        email = f"{expected_role}@example.com"
        profile = ProfileModel(
            id=user_id,
            email=email,
            first_name="Test",
            last_name="User",
            role=expected_role,
        )

        class FakeAuthRepo:
            def sign_in_with_password(self, **_kwargs):
                return SimpleNamespace(
                    user=SimpleNamespace(id=user_id, email=email, user_metadata={}),
                    session=SimpleNamespace(
                        access_token=f"access-{expected_role}",
                        refresh_token=f"refresh-{expected_role}",
                        expires_in=3600,
                    ),
                )

            def refresh_session(self, refresh_token):
                assert refresh_token == f"refresh-{expected_role}"
                return SimpleNamespace(
                    user=SimpleNamespace(id=user_id, email=email, user_metadata={}),
                    session=SimpleNamespace(
                        access_token=f"access-{expected_role}-2",
                        refresh_token=f"refresh-{expected_role}-2",
                        expires_in=3600,
                    ),
                )

        class FakeUserRepo:
            def get_profile_by_id(self, requested_id):
                return profile if requested_id == user_id else None

            def upsert_profile(self, _payload):
                raise AssertionError("No debe crear perfil cuando ya existe")

        service = AuthService(auth_repo=FakeAuthRepo(), user_repo=FakeUserRepo())
        login = asyncio.run(
            service.login(SimpleNamespace(email=email, password="secret"))
        )
        refreshed = asyncio.run(
            service.refresh_token(SimpleNamespace(refresh_token=login.refresh_token))
        )
        assert login.user.role == expected_role
        assert refreshed.user.role == expected_role


def test_list_athletes_batches_profiles_and_pending_unlinks(monkeypatch):
    repo = MemoryTrainerRepository()
    rel_1 = {**repo.relationship, "id": "rel-1", "athlete_id": "athlete-1"}
    rel_2 = {**repo.relationship, "id": "rel-2", "athlete_id": "athlete-2"}
    batch_profile_calls = []
    batch_pending_calls = []
    get_profile_calls = []

    repo.list_relationships = lambda _uid, _role: [rel_1, rel_2]
    repo.get_profile = lambda uid: get_profile_calls.append(uid)

    def batch_profiles(ids):
        batch_profile_calls.append(list(ids))
        return {
            "athlete-1": repo.profile,
            "athlete-2": {
                "id": "athlete-2",
                "email": "athlete2@example.com",
                "first_name": "Bea",
                "last_name": "Lifter",
                "role": "athlete",
                "profile_image_url": "https://img.test/bea.png",
            },
        }

    def batch_pending(ids):
        batch_pending_calls.append(list(ids))
        return {"rel-2"}

    repo.get_profiles_by_ids = batch_profiles
    repo.pending_unlink_relationship_ids = batch_pending
    service = make_service(monkeypatch, repo=repo)

    athletes = asyncio.run(service.list_athletes(user()))
    assert get_profile_calls == []
    assert batch_profile_calls == [["athlete-1", "athlete-2"]]
    assert batch_pending_calls == [["rel-1", "rel-2"]]
    assert len(athletes) == 2
    assert athletes[0].relationship_id == "rel-1"
    assert athletes[0].unlink_pending is False
    assert athletes[1].relationship_id == "rel-2"
    assert athletes[1].unlink_pending is True


def test_get_athlete_detail_uses_has_coach_relationship(monkeypatch):
    repo = MemoryTrainerRepository()
    repo.active.add("athlete-1")
    coach_rel_calls = []
    repo.has_coach_relationship = lambda cid, aid: (
        coach_rel_calls.append((cid, aid)) or (cid == "trainer-1" and aid == "athlete-1")
    )
    repo.list_relationships = lambda *_args: (_ for _ in ()).throw(
        AssertionError("No debe listar todas las relaciones")
    )

    class FakeRoutineRepo:
        def active_routine(self, _aid):
            return None

    service = TrainerService(
        repo,
        MemoryRecordRepository(),
        MemoryAuthRepository(),
        routine_repository=FakeRoutineRepo(),
    )
    detail = asyncio.run(service.get_athlete_detail(user(), "athlete-1"))
    assert isinstance(detail, AthleteDetailResponse)
    assert detail.athlete.id == "athlete-1"
    assert detail.records == []
    assert detail.routine is None
    assert coach_rel_calls == [("trainer-1", "athlete-1")]


def test_notify_unlink_complete_resilience(monkeypatch):
    repo = MemoryTrainerRepository()
    service = make_service(monkeypatch, repo=repo)
    attempted = []

    def fail_first_email(recipient, *_args):
        attempted.append(recipient)
        if len(attempted) == 1:
            raise RuntimeError("Resend timeout")

    monkeypatch.setattr("app.services.trainer_service.send_action_email", fail_first_email)
    asyncio.run(service._notify_unlink_complete(repo.relationship))
    assert attempted == ["coach@example.com", "athlete@example.com"]

    repo.get_profiles_by_ids = lambda _ids: (_ for _ in ()).throw(RuntimeError("DB down"))
    asyncio.run(service._notify_unlink_complete(repo.relationship))


def test_admin_end_relationship_and_confirm_unlink_http_dependencies(monkeypatch):
    import importlib

    auth_repo_module = importlib.import_module("app.repositories.auth_repository")
    repo = MemoryTrainerRepository()
    service = make_service(monkeypatch, repo=repo)
    raw_token = "t" * 40
    repo.create_unlink_request(
        {
            "relationship_id": "rel-1",
            "requested_by": "trainer-1",
            "confirmer_id": "athlete-1",
            "recipient_email": "athlete@example.com",
            "token_hash": service._hash_token(raw_token),
            "status": "pending",
        }
    )

    client = TestClient(app)
    app.dependency_overrides[get_trainer_service] = lambda: service
    try:
        for denied_role in ("coach", "athlete"):
            app.dependency_overrides[get_current_user] = lambda r=denied_role: user(role=r)
            res = client.post("/api/v1/trainers/admin/relationships/rel-1/end")
            assert res.status_code == 403

        app.dependency_overrides[get_current_user] = lambda: user(role="admin")
        res_admin = client.post("/api/v1/trainers/admin/relationships/rel-1/end")
        assert res_admin.status_code == 200
        assert res_admin.json() == {"message": "Relación finalizada por administración."}

        repo.relationship["status"] = "active"
        athlete_unverified = user(
            role="athlete", email="athlete@example.com", user_id="athlete-1", verified=False
        )
        app.dependency_overrides[get_current_user] = lambda: athlete_unverified

        monkeypatch.setattr(
            auth_repo_module,
            "get_auth_repository",
            lambda: SimpleNamespace(
                get_user_by_id=lambda _uid: SimpleNamespace(
                    user=SimpleNamespace(email="athlete@example.com", email_confirmed_at=None)
                )
            ),
        )
        res_unverified = client.post("/api/v1/trainers/unlink/confirm", json={"token": raw_token})
        assert res_unverified.status_code == 403

        monkeypatch.setattr(
            auth_repo_module,
            "get_auth_repository",
            lambda: SimpleNamespace(
                get_user_by_id=lambda _uid: (_ for _ in ()).throw(RuntimeError("Auth down"))
            ),
        )
        res_503 = client.post("/api/v1/trainers/unlink/confirm", json={"token": raw_token})
        assert res_503.status_code == 503

        monkeypatch.setattr(
            auth_repo_module,
            "get_auth_repository",
            lambda: SimpleNamespace(
                get_user_by_id=lambda _uid: SimpleNamespace(
                    user=SimpleNamespace(
                        email="athlete@example.com",
                        email_confirmed_at="2026-12-02T00:00:00Z",
                    )
                )
            ),
        )
        res_ok = client.post("/api/v1/trainers/unlink/confirm", json={"token": raw_token})
        assert res_ok.status_code == 200
        assert res_ok.json() == {"message": "Relación finalizada."}
    finally:
        app.dependency_overrides.clear()

