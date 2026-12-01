from datetime import datetime, timezone
from uuid import UUID

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.sponsor import SponsorResponse
from app.services.sponsor_service import get_sponsor_service


SPONSOR = SponsorResponse(
    id="f34d2f3e-83d6-4dda-a3d3-37a2ce70be51",
    name="Marca aliada",
    tagline="Suplementación oficial",
    image_url="https://example.com/logo.png",
    target_url="https://example.com/",
    is_active=True,
    click_count=0,
    created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
)


class FakeSponsorService:
    def __init__(self, sponsor=SPONSOR):
        self.sponsor = sponsor
        self.clicked_ids = []

    async def get_active(self):
        return self.sponsor

    async def register_click(self, sponsor_id: UUID):
        self.clicked_ids.append(sponsor_id)


client = TestClient(app)


def test_get_active_sponsor_returns_latest_or_null():
    service = FakeSponsorService()
    app.dependency_overrides[get_sponsor_service] = lambda: service
    try:
        response = client.get("/api/v1/sponsors/active")
        assert response.status_code == 200
        assert response.json()["name"] == "Marca aliada"

        service.sponsor = None
        response = client.get("/api/v1/sponsors/active")
        assert response.status_code == 200
        assert response.json() is None
    finally:
        app.dependency_overrides.pop(get_sponsor_service, None)


def test_sponsor_click_endpoint_uses_uuid_and_returns_no_content():
    service = FakeSponsorService()
    app.dependency_overrides[get_sponsor_service] = lambda: service
    try:
        response = client.post(f"/api/v1/sponsors/{SPONSOR.id}/click")
        assert response.status_code == 204
        assert service.clicked_ids == [UUID(SPONSOR.id)]

        invalid_response = client.post("/api/v1/sponsors/not-a-uuid/click")
        assert invalid_response.status_code == 422
    finally:
        app.dependency_overrides.pop(get_sponsor_service, None)


def test_sponsor_service_returns_not_found_for_missing_active_sponsor():
    import asyncio

    import pytest
    from fastapi import HTTPException

    from app.services.sponsor_service import SponsorService

    class MissingSponsorRepository:
        def increment_click(self, _sponsor_id):
            return False

    with pytest.raises(HTTPException) as error:
        asyncio.run(SponsorService(MissingSponsorRepository()).register_click(UUID(SPONSOR.id)))
    assert error.value.status_code == 404


def test_sponsor_click_count_is_incremented_atomically_by_migration():
    from pathlib import Path

    migration = (Path(__file__).parents[1] / "supabase/schema_sponsors.sql").read_text()
    assert "SET click_count = click_count + 1" in migration
    assert "GRANT EXECUTE ON FUNCTION public.increment_sponsor_click(UUID) TO service_role" in migration
    assert "USING (is_active = TRUE)" in migration
