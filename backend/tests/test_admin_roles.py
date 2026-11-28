from fastapi.testclient import TestClient

from app.core.security import get_current_user, require_admin_user
from app.main import app
from app.schemas.user import UserProfileResponse
from app.services.user_service import get_user_service


client = TestClient(app)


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
        role="trainer",
    )

    class FakeUserService:
        async def list_users(self, limit, offset):
            assert (limit, offset) == (50, 0)
            return [updated]

        async def update_user_role(self, current_admin, user_id, role):
            assert current_admin.id == admin.id
            assert user_id == updated.id
            assert role == "trainer"
            return updated

    app.dependency_overrides[require_admin_user] = lambda: admin
    app.dependency_overrides[get_user_service] = lambda: FakeUserService()
    try:
        response = client.get("/api/v1/users/admin")
        assert response.status_code == 200
        assert response.json()[0]["role"] == "trainer"

        response = client.patch(
            "/api/v1/users/admin/athlete-uuid/role",
            json={"role": "trainer"},
        )
        assert response.status_code == 200
        assert response.json()["role"] == "trainer"
    finally:
        app.dependency_overrides.clear()

    app.dependency_overrides[get_current_user] = lambda: UserProfileResponse(
        id="trainer-uuid",
        email="trainer@mio.app",
        first_name="Trainer",
        last_name="User",
        role="trainer",
    )
    try:
        response = client.patch(
            "/api/v1/users/admin/athlete-uuid/role",
            json={"role": "trainer"},
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
