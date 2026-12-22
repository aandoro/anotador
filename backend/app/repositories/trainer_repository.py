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

    def search_athletes_by_name(self, query: str) -> List[Dict[str, Any]]:
        terms = query.strip().split()
        if not terms:
            return []

        profiles: Dict[str, Dict[str, Any]] = {}

        def find(
            column: str,
            value: str,
            other_column: Optional[str] = None,
            other_value: Optional[str] = None,
        ):
            escaped_value = value.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
            request = (
                self.client.table("profiles")
                .select("id,email,first_name,last_name,profile_image_url,role")
                .eq("role", "athlete")
                .ilike(column, f"%{escaped_value}%")
            )
            if other_column and other_value:
                escaped_other = other_value.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
                request = request.ilike(other_column, f"%{escaped_other}%")
            result = request.limit(50).execute()
            for profile in result.data or []:
                profiles[profile["id"]] = profile

        if len(terms) == 1:
            find("first_name", terms[0])
            find("last_name", terms[0])
        else:
            find("first_name", terms[0], "last_name", " ".join(terms[1:]))
            find("last_name", terms[0], "first_name", " ".join(terms[1:]))

        return list(profiles.values())[:20]

    def available_athletes(self, profiles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if not profiles:
            return []
        athlete_ids = [profile["id"] for profile in profiles]
        emails = [profile["email"].strip().lower() for profile in profiles]
        active = (
            self.client.table("trainer_athletes")
            .select("athlete_id")
            .in_("athlete_id", athlete_ids)
            .eq("status", "active")
            .execute()
        )
        pending = (
            self.client.table("trainer_invitations")
            .select("email_normalized")
            .in_("email_normalized", emails)
            .eq("status", "pending")
            .gt("expires_at", datetime.now(timezone.utc).isoformat())
            .execute()
        )
        unavailable_ids = {row["athlete_id"] for row in active.data or []}
        pending_emails = {row["email_normalized"] for row in pending.data or []}
        return [
            profile
            for profile in profiles
            if profile["id"] not in unavailable_ids
            and profile["email"].strip().lower() not in pending_emails
        ]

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

    def find_coach_by_code(self, code: str) -> Optional[Dict[str, Any]]:
        result = (
            self.client.table("profiles")
            .select("id,role,coach_code")
            .eq("coach_code", code)
            .eq("role", "coach")
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else None

    def link_athlete_by_code(self, athlete_id: str, code: str) -> Dict[str, Any]:
        result = self.client.rpc(
            "link_athlete_with_coach_code",
            {"p_athlete_id": athlete_id, "p_coach_code": code},
        ).execute()
        if not result.data:
            raise ValueError("Código inválido o el atleta ya tiene un entrenador")
        return result.data[0] if isinstance(result.data, list) else result.data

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
