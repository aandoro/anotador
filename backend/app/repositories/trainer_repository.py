from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.supabase import get_supabase_admin_client, supabase_admin_client


class TrainerRepository:
    """Persistence adapter for trainer invitations and relationship history."""

    def __init__(self, admin_client=None):
        self._admin_client = admin_client

    @property
    def client(self):
        return self._admin_client or supabase_admin_client or get_supabase_admin_client()

    def find_athlete_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        result = (
            self.client.table("profiles")
            .select("id,email,first_name,last_name,profile_image_url,role")
            .eq("email", email)
            .limit(2)
            .execute()
        )
        return result.data[0] if result.data else None

    def has_active_relationship(self, athlete_id: str) -> bool:
        result = (
            self.client.table("trainer_athletes")
            .select("id")
            .eq("athlete_id", athlete_id)
            .eq("status", "active")
            .limit(1)
            .execute()
        )
        return bool(result.data)

    def has_pending_invitation(self, email: str) -> bool:
        result = (
            self.client.table("trainer_invitations")
            .select("id")
            .eq("email_normalized", email)
            .eq("status", "pending")
            .gt("expires_at", datetime.now(timezone.utc).isoformat())
            .limit(1)
            .execute()
        )
        return bool(result.data)

    def create_invitation(self, row: Dict[str, Any]) -> Dict[str, Any]:
        (
            self.client.table("trainer_invitations")
            .update({"status": "expired"})
            .eq("email_normalized", row["email_normalized"])
            .eq("status", "pending")
            .lte("expires_at", datetime.now(timezone.utc).isoformat())
            .execute()
        )
        result = self.client.table("trainer_invitations").insert(row).execute()
        if not result.data:
            raise RuntimeError("No se pudo crear la invitación")
        return result.data[0]

    def accept_invitation(self, token_hash: str, athlete_id: str, email: str) -> Dict[str, Any]:
        existing = (
            self.client.table("trainer_invitations")
            .select("status,email_normalized,accepted_athlete_id,accepted_relationship_id")
            .eq("token_hash", token_hash)
            .limit(1)
            .execute()
        )
        if existing.data:
            row = existing.data[0]
            if (
                row["status"] == "accepted"
                and row["email_normalized"] == email.strip().lower()
                and row["accepted_athlete_id"] == athlete_id
            ):
                relationship = (
                    self.client.table("trainer_athletes")
                    .select("*")
                    .eq("id", row["accepted_relationship_id"])
                    .limit(1)
                    .execute()
                )
                if relationship.data:
                    return relationship.data[0]
        result = self.client.rpc(
            "accept_trainer_invitation",
            {"p_token_hash": token_hash, "p_athlete_id": athlete_id, "p_email": email},
        ).execute()
        if not result.data:
            raise ValueError("La invitación no existe, venció o ya fue utilizada")
        return result.data[0] if isinstance(result.data, list) else result.data

    def cancel_invitation(self, token_hash: str) -> None:
        self.client.table("trainer_invitations").update({"status": "cancelled"}).eq(
            "token_hash", token_hash
        ).eq("status", "pending").execute()

    def list_relationships(self, user_id: str, role: str) -> List[Dict[str, Any]]:
        key = "trainer_id" if role == "trainer" else "athlete_id"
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

    def has_pending_unlink(self, relationship_id: str) -> bool:
        result = (
            self.client.table("trainer_unlink_requests")
            .select("id")
            .eq("relationship_id", relationship_id)
            .eq("status", "pending")
            .gt("expires_at", datetime.now(timezone.utc).isoformat())
            .limit(1)
            .execute()
        )
        return bool(result.data)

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
