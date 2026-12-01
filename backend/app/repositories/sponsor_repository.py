from typing import Optional
from uuid import UUID

from app.core.supabase import get_supabase_admin_client, supabase_admin_client
from app.models.sponsor import SponsorModel


class SponsorRepository:
    def __init__(self, admin_client=None):
        self._admin_client = admin_client

    @property
    def admin_client(self):
        return self._admin_client or supabase_admin_client or get_supabase_admin_client()

    def get_active(self) -> Optional[SponsorModel]:
        result = (
            self.admin_client.table("sponsors")
            .select("*")
            .eq("is_active", True)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        return SponsorModel(**result.data[0]) if result.data else None

    def increment_click(self, sponsor_id: UUID) -> bool:
        result = self.admin_client.rpc(
            "increment_sponsor_click",
            {"p_sponsor_id": str(sponsor_id)},
        ).execute()
        if result.data is None:
            return False
        if not isinstance(result.data, int):
            raise RuntimeError("Respuesta inesperada al incrementar clics del sponsor")
        return True


sponsor_repository = SponsorRepository()


def get_sponsor_repository() -> SponsorRepository:
    return sponsor_repository
