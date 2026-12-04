from typing import Any, Dict, Optional

from app.core.supabase import get_supabase_admin_client, supabase_admin_client
from app.models.routine import RoutineVersionModel


class RoutineVersionConflictError(RuntimeError):
    """Raised when an edit is based on a routine version that is no longer active."""


class RoutineRepository:
    """Persistence adapter for immutable routine versions."""

    def __init__(self, admin_client=None):
        self._admin_client = admin_client

    @property
    def client(self):
        return self._admin_client or supabase_admin_client or get_supabase_admin_client()

    def active_routine(self, athlete_id: str) -> Optional[RoutineVersionModel]:
        result = (
            self.client.table("routine_versions")
            .select("*")
            .eq("athlete_id", athlete_id)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        if not result.data:
            return None
        version = result.data[0]
        exercises = (
            self.client.table("routine_exercises")
            .select("*")
            .eq("routine_version_id", version["id"])
            .order("week_number")
            .order("day_number")
            .order("day")
            .order("sort_order")
            .order("position")
            .execute()
        )
        return RoutineVersionModel(**{**version, "exercises": exercises.data or []})

    def list_exercises_for_version(self, version_id: str) -> list[dict[str, Any]]:
        result = (
            self.client.table("routine_exercises")
            .select("*")
            .eq("routine_version_id", version_id)
            .order("position")
            .execute()
        )
        return result.data or []

    def activate_version(
        self, athlete_id: str, created_by: str, exercises: list[dict]
    ) -> RoutineVersionModel:
        result = self.client.rpc(
            "activate_routine_version",
            {"p_athlete_id": athlete_id, "p_created_by": created_by, "p_exercises": exercises},
        ).execute()
        if not result.data:
            raise RuntimeError("No se pudo activar la rutina")
        version = result.data[0] if isinstance(result.data, list) else result.data
        return RoutineVersionModel(**version)

    def activate_version_if_current(
        self,
        athlete_id: str,
        created_by: str,
        expected_version_id: str,
        exercises: list[dict],
    ) -> RoutineVersionModel:
        try:
            result = self.client.rpc(
                "activate_routine_version_if_current",
                {
                    "p_athlete_id": athlete_id,
                    "p_created_by": created_by,
                    "p_expected_version_id": expected_version_id,
                    "p_exercises": exercises,
                },
            ).execute()
        except Exception as exc:
            if getattr(exc, "code", None) == "40001":
                raise RoutineVersionConflictError from exc
            raise
        if not result.data:
            raise RuntimeError("No se pudo activar la rutina")
        version = result.data[0] if isinstance(result.data, list) else result.data
        return RoutineVersionModel(**version)

    def active_exercise_name(self, athlete_id: str, exercise_id: str) -> Optional[str]:
        result = (
            self.client.table("routine_exercises")
            .select("id,exercise_name,routine_version_id,routine_versions!inner(athlete_id,is_active)")
            .eq("id", exercise_id)
            .eq("routine_versions.athlete_id", athlete_id)
            .eq("routine_versions.is_active", True)
            .limit(1)
            .execute()
        )
        return result.data[0]["exercise_name"] if result.data else None


routine_repository = RoutineRepository()


def get_routine_repository() -> RoutineRepository:
    return routine_repository
