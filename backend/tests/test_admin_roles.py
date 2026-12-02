from fastapi.testclient import TestClient
import asyncio
import re
import pytest
from app.models.user import ProfileModel

from app.core.security import get_current_user, require_admin_user
from app.main import app
from app.schemas.user import UserProfileResponse
from app.services.user_service import get_user_service


client = TestClient(app)


def test_admin_coach_provisioning_assigns_permanent_code():
    class FakeRepository:
        def __init__(self):
            self.profile = ProfileModel(
                id="athlete-1",
                email="athlete@mio.app",
                first_name="Athlete",
                last_name="One",
                role="athlete",
            )
            self.codes = set()

        def get_profile_by_id(self, _user_id):
            return self.profile

        def coach_code_exists(self, code):
            return code in self.codes

        def update_profile(self, _user_id, values):
            if "coach_code" in values:
                self.codes.add(values["coach_code"])
            self.profile = self.profile.model_copy(update=values)
            return self.profile

        def count_profiles_by_role(self, _role):
            return 2

    from app.services.user_service import UserService

    repository = FakeRepository()
    service = UserService(user_repo=repository)
    admin = UserProfileResponse(
        id="admin-1",
        email="admin@mio.app",
        first_name="Admin",
        last_name="One",
        role="admin",
    )
    provisioned = asyncio.run(service.update_user_role(admin, "athlete-1", "coach"))
    assert re.fullmatch(r"MIO-[A-Z0-9]{8}", provisioned.coach_code)
    changed = asyncio.run(service.update_user_role(admin, "athlete-1", "athlete"))
    assert changed.coach_code == provisioned.coach_code

    non_admin = admin.model_copy(update={"role": "athlete"})
    with pytest.raises(Exception):
        asyncio.run(service.update_user_role(non_admin, "athlete-1", "coach"))


def test_admin_user_role_management_is_protected():
    admin = UserProfileResponse(
        id="admin-uuid",
        email="admin@mio.app",
        first_name="Admin",
        last_name="User",
        role="admin",
    )
    updated = UserProfileResponse(
        id="athlete-uuid",
        email="athlete@mio.app",
        first_name="Athlete",
        last_name="User",
        role="coach",
    )

    class FakeUserService:
        async def list_users(self, limit, offset):
            assert (limit, offset) == (50, 0)
            return [updated]

        async def update_user_role(self, current_admin, user_id, role):
            assert current_admin.id == admin.id
            assert user_id == updated.id
            assert role == "coach"
            return updated

    app.dependency_overrides[require_admin_user] = lambda: admin
    app.dependency_overrides[get_user_service] = lambda: FakeUserService()
    try:
        response = client.get("/api/v1/users/admin")
        assert response.status_code == 200
        assert response.json()[0]["role"] == "coach"

        response = client.patch(
            "/api/v1/users/admin/athlete-uuid/role",
            json={"role": "coach"},
        )
        assert response.status_code == 200
        assert response.json()["role"] == "coach"
    finally:
        app.dependency_overrides.clear()

    app.dependency_overrides[get_current_user] = lambda: UserProfileResponse(
        id="trainer-uuid",
        email="trainer@mio.app",
        first_name="Trainer",
        last_name="User",
        role="coach",
    )
    try:
        response = client.patch(
            "/api/v1/users/admin/athlete-uuid/role",
            json={"role": "coach"},
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
