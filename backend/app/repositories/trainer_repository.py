from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.supabase import get_supabase_admin_client, supabase_admin_client


class TrainerRepository:
    """Persistence adapter for trainer-athlete relationships and unlink requests."""

    def __init__(self, admin_client=None):
        self._admin_client = admin_client

    @property
    def client(self):
        return self._admin_client or supabase_admin_client or get_supabase_admin_client()

    def has_coach_relationship(self, coach_id: str, athlete_id: str) -> bool:
        result = (
            self.client.table("trainer_athletes")
            .select("id")
            .eq("trainer_id", coach_id)
            .eq("athlete_id", athlete_id)
            .eq("status", "active")
            .limit(1)
            .execute()
        )
        return bool(result.data)

    def link_athlete_by_code(self, athlete_id: str, code: str) -> Dict[str, Any]:
        result = self.client.rpc(
            "link_athlete_with_coach_code",
            {"p_athlete_id": athlete_id, "p_coach_code": code},
        ).execute()
        if not result.data:
            raise ValueError("Código inválido o el atleta ya tiene un entrenador")
        return result.data[0] if isinstance(result.data, list) else result.data

    def list_relationships(self, user_id: str, role: str) -> List[Dict[str, Any]]:
        key = "trainer_id" if role == "coach" else "athlete_id"
        result = (
            self.client.table("trainer_athletes")
            .select("*")
            .eq(key, user_id)
            .eq("status", "active")
            .order("created_at", desc=True)
            .execute()
        )
        return result.data or []

    def get_relationship(self, relationship_id: str) -> Optional[Dict[str, Any]]:
        result = (
            self.client.table("trainer_athletes")
            .select("*")
            .eq("id", relationship_id)
            .eq("status", "active")
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else None

    def get_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        result = (
            self.client.table("profiles")
            .select("id,first_name,last_name,profile_image_url,role,email")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else None

    def get_profiles_by_ids(self, user_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        if not user_ids:
            return {}
        unique_ids = list(dict.fromkeys(user_ids))
        result = (
            self.client.table("profiles")
            .select("id,first_name,last_name,profile_image_url,role,email")
            .in_("id", unique_ids)
            .execute()
        )
        return {row["id"]: row for row in result.data or []}

    def create_unlink_request(self, row: Dict[str, Any]) -> Dict[str, Any]:
        (
            self.client.table("trainer_unlink_requests")
            .update({"status": "expired"})
            .eq("relationship_id", row["relationship_id"])
            .eq("status", "pending")
            .lte("expires_at", datetime.now(timezone.utc).isoformat())
            .execute()
        )
        result = self.client.table("trainer_unlink_requests").insert(row).execute()
        if not result.data:
            raise RuntimeError("No se pudo crear la solicitud")
        return result.data[0]

    def pending_unlink_relationship_ids(self, relationship_ids: List[str]) -> set[str]:
        if not relationship_ids:
            return set()
        unique_ids = list(dict.fromkeys(relationship_ids))
        result = (
            self.client.table("trainer_unlink_requests")
            .select("relationship_id")
            .in_("relationship_id", unique_ids)
            .eq("status", "pending")
            .gt("expires_at", datetime.now(timezone.utc).isoformat())
            .execute()
        )
        return {row["relationship_id"] for row in result.data or []}

    def cancel_unlink_request(self, token_hash: str) -> None:
        self.client.table("trainer_unlink_requests").update({"status": "cancelled"}).eq(
            "token_hash", token_hash
        ).eq("status", "pending").execute()

    def confirm_unlink(self, token_hash: str, confirmer_id: str, email: str) -> Dict[str, Any]:
        existing = (
            self.client.table("trainer_unlink_requests")
            .select("status,confirmer_id,recipient_email,relationship_id")
            .eq("token_hash", token_hash)
            .limit(1)
            .execute()
        )
        if existing.data:
            request = existing.data[0]
            if (
                request["status"] == "confirmed"
                and request["confirmer_id"] == confirmer_id
                and request["recipient_email"] == email.strip().lower()
            ):
                relationship = (
                    self.client.table("trainer_athletes")
                    .select("*")
                    .eq("id", request["relationship_id"])
                    .eq("status", "ended")
                    .limit(1)
                    .execute()
                )
                if relationship.data:
                    return {**relationship.data[0], "_already_confirmed": True}
        result = self.client.rpc(
            "confirm_trainer_unlink",
            {"p_token_hash": token_hash, "p_confirmer_id": confirmer_id, "p_email": email},
        ).execute()
        if not result.data:
            raise ValueError("La confirmación no existe, venció o ya fue utilizada")
        return result.data[0] if isinstance(result.data, list) else result.data

    def end_relationship(self, relationship_id: str, admin_id: str) -> Optional[Dict[str, Any]]:
        result = self.client.rpc(
            "admin_end_trainer_relationship",
            {"p_relationship_id": relationship_id, "p_admin_id": admin_id},
        )
        response = result.execute()
        return response.data[0] if response.data else None


trainer_repository = TrainerRepository()


def get_trainer_repository() -> TrainerRepository:
    return trainer_repository
