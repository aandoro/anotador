from typing import List, Dict, Any, Optional
from app.core.supabase import supabase_admin_client, get_supabase_admin_client
from app.models.personal_record import PersonalRecordModel


class PersonalRecordRepository:
    """
    Repositorio de datos para récords personales (PRs).
    Única capa autorizada para consultar y modificar la tabla 'personal_records' en Supabase.
    """

    def __init__(self, admin_client=None):
        self._admin_client = admin_client

    @property
    def admin_client(self):
        return self._admin_client or supabase_admin_client or get_supabase_admin_client()

    def list_by_user_id(self, user_id: str) -> List[PersonalRecordModel]:
        """
        Retorna la lista de récords personales pertenecientes al usuario indicado,
        ordenados de forma descendente por fecha de récord.
        """
        res = (
            self.admin_client.table("personal_records")
            .select("*")
            .eq("user_id", user_id)
            .order("record_date", desc=True)
            .execute()
        )
        if res.data:
            return [PersonalRecordModel(**row) for row in res.data]
        return []

    def create(self, record_data: Dict[str, Any]) -> PersonalRecordModel:
        """
        Inserta un nuevo récord personal en Supabase.
        """
        payload = dict(record_data)
        if hasattr(payload.get("record_date"), "isoformat"):
            payload["record_date"] = payload["record_date"].isoformat()

        res = (
            self.admin_client.table("personal_records")
            .insert(payload)
            .execute()
        )
        if res.data and len(res.data) > 0:
            return PersonalRecordModel(**res.data[0])
        raise RuntimeError("No se retornaron datos al registrar el récord personal")

    def get_by_id(self, record_id: str) -> Optional[PersonalRecordModel]:
        """
        Retorna el récord personal por su ID, o None si no existe.
        """
        res = (
            self.admin_client.table("personal_records")
            .select("*")
            .eq("id", record_id)
            .execute()
        )
        if res.data and len(res.data) > 0:
            return PersonalRecordModel(**res.data[0])
        return None

    def update(
        self, record_id: str, user_id: str, update_data: Dict[str, Any]
    ) -> Optional[PersonalRecordModel]:
        """
        Actualiza un récord personal verificando que pertenezca al usuario indicado.
        """
        payload = dict(update_data)
        if hasattr(payload.get("record_date"), "isoformat"):
            payload["record_date"] = payload["record_date"].isoformat()

        res = (
            self.admin_client.table("personal_records")
            .update(payload)
            .eq("id", record_id)
            .eq("user_id", user_id)
            .execute()
        )
        if res.data and len(res.data) > 0:
            return PersonalRecordModel(**res.data[0])
        return None

    def delete(self, record_id: str, user_id: str) -> bool:
        """
        Elimina un récord personal verificando que pertenezca al usuario indicado.
        """
        (
            self.admin_client.table("personal_records")
            .delete()
            .eq("id", record_id)
            .eq("user_id", user_id)
            .execute()
        )
        return True

    def replace_by_routine_lineage(
        self,
        user_id: str,
        lineage_id: str,
        records: List[Dict[str, Any]],
    ) -> List[PersonalRecordModel]:
        """
        Reemplaza de forma idempotente los PRs asociados a un ejercicio de rutina
        identificado por su lineage_id.
        """
        (
            self.admin_client.table("personal_records")
            .delete()
            .eq("user_id", user_id)
            .eq("routine_exercise_lineage_id", lineage_id)
            .execute()
        )
        if not records:
            return []

        payloads: List[Dict[str, Any]] = []
        for record_data in records:
            payload = dict(record_data)
            if hasattr(payload.get("record_date"), "isoformat"):
                payload["record_date"] = payload["record_date"].isoformat()
            payloads.append(payload)

        res = (
            self.admin_client.table("personal_records")
            .insert(payloads)
            .execute()
        )
        return [PersonalRecordModel(**row) for row in (res.data or [])]


personal_record_repository = PersonalRecordRepository()


def get_personal_record_repository() -> PersonalRecordRepository:
    return personal_record_repository
