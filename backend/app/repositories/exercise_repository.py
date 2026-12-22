from types import MappingProxyType
from typing import List, Optional
from app.core.supabase import supabase_admin_client, get_supabase_admin_client
from app.models.exercise import ExerciseModel

# Datos semilla inmutables para seed_defaults y backend/scripts/seed_exercises.py
STANDARD_EXERCISES = tuple(
    MappingProxyType(item)
    for item in (
        {"id": "ex-001", "name": "Sentadilla Trasera"},
        {"id": "ex-002", "name": "Sentadilla Frontal"},
        {"id": "ex-003", "name": "Press de Banca Plano"},
        {"id": "ex-004", "name": "Press de Banca Inclinado"},
        {"id": "ex-005", "name": "Peso Muerto Convencional"},
        {"id": "ex-006", "name": "Peso Muerto Sumo"},
        {"id": "ex-007", "name": "Peso Muerto Rumano"},
        {"id": "ex-008", "name": "Press Militar con Barra"},
        {"id": "ex-009", "name": "Press Militar con Mancuernas"},
        {"id": "ex-010", "name": "Remo con Barra"},
        {"id": "ex-011", "name": "Dominadas Lastradas"},
        {"id": "ex-012", "name": "Fondos en Paralelas"},
        {"id": "ex-013", "name": "Hip Thrust"},
        {"id": "ex-014", "name": "Prensa de Piernas"},
        {"id": "ex-015", "name": "Zancadas con Mancuernas"},
    )
)


class ExerciseRepository:
    """
    Repositorio de datos para el catálogo de ejercicios.
    Única capa autorizada para consultar la tabla 'exercises' en Supabase.
    """

    def __init__(self, admin_client=None):
        self._admin_client = admin_client

    @property
    def admin_client(self):
        return self._admin_client or supabase_admin_client or get_supabase_admin_client()

    def search_by_name(self, query: str, limit: int = 20) -> List[ExerciseModel]:
        """
        Busca ejercicios por coincidencia parcial insensible a mayúsculas/minúsculas.
        """
        clean_query = query.strip()
        escaped = (
            clean_query.replace("\\", "\\\\")
            .replace("%", r"\%")
            .replace("_", r"\_")
        )
        res = (
            self.admin_client.table("exercises")
            .select("id, name")
            .ilike("name", f"%{escaped}%")
            .limit(limit)
            .execute()
        )
        if res.data:
            return [ExerciseModel(**item) for item in res.data]
        return []

    def list_catalog(self) -> List[ExerciseModel]:
        """Return the persisted catalog."""
        res = self.admin_client.table("exercises").select("id,name").order("name").execute()
        return [ExerciseModel(**row) for row in res.data or []]

    def create(self, name: str) -> ExerciseModel:
        """
        Inserta un nuevo ejercicio en la tabla 'exercises' de Supabase.
        """
        clean_name = name.strip()
        try:
            res = (
                self.admin_client.table("exercises")
                .insert({"name": clean_name})
                .execute()
            )
        except Exception as e:
            err_str = str(e).lower()
            if (
                getattr(e, "code", None) == "23505"
                or "duplicate" in err_str
                or "unique" in err_str
            ):
                raise ValueError(
                    f"El ejercicio '{clean_name}' ya existe en el catálogo"
                ) from e
            raise

        if res.data and len(res.data) > 0:
            return ExerciseModel(**res.data[0])
        raise RuntimeError("No se retornaron datos al registrar el ejercicio")

    def seed_defaults(self, catalog: Optional[List[str]] = None) -> int:
        """
        Siembra el catálogo inicial de ejercicios en la tabla 'exercises' de Supabase.
        Retorna la cantidad de ejercicios sembrados / procesados.
        """
        names_to_seed = catalog or [ex["name"] for ex in STANDARD_EXERCISES]
        payload = [{"name": name.strip()} for name in names_to_seed]
        res = (
            self.admin_client.table("exercises")
            .upsert(payload, on_conflict="name")
            .execute()
        )
        if res.data:
            return len(res.data)
        return len(names_to_seed)


exercise_repository = ExerciseRepository()


def get_exercise_repository() -> ExerciseRepository:
    return exercise_repository
