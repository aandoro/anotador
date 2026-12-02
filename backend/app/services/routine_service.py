import asyncio
import io
import math
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, UploadFile
from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.datavalidation import DataValidation

from app.repositories.exercise_repository import ExerciseRepository, get_exercise_repository
from app.repositories.routine_repository import RoutineRepository, get_routine_repository
from app.repositories.trainer_repository import TrainerRepository, get_trainer_repository
from app.schemas.routine import RoutineImportResponse
from app.schemas.user import UserProfileResponse

MAX_WORKBOOK_BYTES = 5 * 1024 * 1024
HEADERS = [
    "Día", "Orden", "Ejercicio", "Series", "Repeticiones", "Peso (kg)",
    "RIR/RPE", "Descanso (seg)", "Notas",
]
class RoutineService:
    def __init__(
        self,
        routine_repository: RoutineRepository | None = None,
        trainer_repository: TrainerRepository | None = None,
        exercise_repository: ExerciseRepository | None = None,
    ):
        self.routines = routine_repository or get_routine_repository()
        self.trainers = trainer_repository or get_trainer_repository()
        self.exercises = exercise_repository or get_exercise_repository()

    async def _authorize(self, user: UserProfileResponse, athlete_id: str) -> None:
        if user.role != "coach":
            raise HTTPException(status_code=403, detail="Solo un entrenador puede gestionar rutinas")
        try:
            linked = await asyncio.to_thread(
                self.trainers.has_coach_relationship, user.id, athlete_id
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail="No se pudo validar la relación") from exc
        if not linked:
            raise HTTPException(status_code=404, detail="Atleta no encontrado")

    async def active_for_athlete(self, user: UserProfileResponse):
        if user.role != "athlete":
            raise HTTPException(status_code=403, detail="Solo atletas pueden consultar su rutina")
        try:
            return await asyncio.to_thread(self.routines.active_routine, user.id)
        except Exception as exc:
            raise HTTPException(status_code=503, detail="No se pudo cargar la rutina") from exc

    async def export(self, user: UserProfileResponse, athlete_id: str) -> tuple[bytes, str]:
        await self._authorize(user, athlete_id)
        try:
            catalog, routine = await asyncio.gather(
                asyncio.to_thread(self.exercises.list_catalog),
                asyncio.to_thread(self.routines.active_routine, athlete_id),
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail="No se pudo cargar el catálogo o rutina") from exc
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Rutina"
        sheet.append(HEADERS)
        catalog_sheet = workbook.create_sheet("Catalogo_Ejercicios")
        catalog_sheet.append(["Ejercicio"])
        for exercise in catalog:
            catalog_sheet.append([exercise.name])
        catalog_end = max(2, len(catalog) + 1)
        validation = DataValidation(
            type="list",
            formula1=f'=INDIRECT("\'Catalogo_Ejercicios\'!$A$2:$A${catalog_end}")',
            allow_blank=False,
        )
        sheet.add_data_validation(validation)
        validation.add("C2:C1048576")
        routine_data = routine.model_dump() if hasattr(routine, "model_dump") else routine
        if routine_data:
            for item in routine_data["exercises"]:
                sheet.append([
                    item["day"], item["sort_order"], item["exercise_name"], item["sets"],
                    item["repetitions"], item["weight_kg"], item.get("rir_rpe"),
                    item.get("rest_seconds"), item.get("notes"),
                ])
        output = io.BytesIO()
        workbook.save(output)
        athlete = await asyncio.to_thread(self.trainers.get_profile, athlete_id)
        if not athlete:
            raise HTTPException(status_code=404, detail="Atleta no encontrado")
        filename = f"rutina_{self._safe_name(athlete['first_name'] + ' ' + athlete['last_name'])}_{datetime.now(timezone.utc):%Y-%m-%d}.xlsx"
        return output.getvalue(), filename

    @staticmethod
    def _safe_name(value: str) -> str:
        normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
        result = re.sub(r"[^a-zA-Z0-9]+", "-", normalized).strip("-").lower()
        return result or "atleta"

    @staticmethod
    def _blank(value: Any) -> bool:
        return value is None or (isinstance(value, str) and not value.strip())

    @staticmethod
    def _number(value: Any) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    async def import_file(
        self, user: UserProfileResponse, athlete_id: str, upload: UploadFile
    ) -> RoutineImportResponse:
        await self._authorize(user, athlete_id)
        data = await upload.read(MAX_WORKBOOK_BYTES + 1)
        if len(data) > MAX_WORKBOOK_BYTES:
            raise HTTPException(status_code=413, detail="El archivo supera el límite de 5 MB")
        workbook = None
        try:
            workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            sheet = workbook.worksheets[0]
            rows = list(sheet.iter_rows(values_only=True))
        except Exception as exc:
            raise HTTPException(status_code=422, detail="El archivo no es un XLSX válido") from exc
        finally:
            if workbook is not None:
                workbook.close()
        if not rows or list(rows[0]) != HEADERS:
            raise HTTPException(status_code=422, detail=[{
                "row": 1, "field": "encabezados",
                "message": f"Se requieren exactamente estas columnas: {', '.join(HEADERS)}",
            }])
        try:
            catalog = await asyncio.to_thread(self.exercises.list_catalog)
        except Exception as exc:
            raise HTTPException(status_code=503, detail="No se pudo consultar el catálogo real") from exc
        valid_names = {exercise.name for exercise in catalog}
        parsed: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []

        def error(row_number: int, field: str, message: str):
            errors.append({"row": row_number, "field": field, "message": message})

        for row_number, row in enumerate(rows[1:], start=2):
            values = list(row[:len(HEADERS)])
            values += [None] * (len(HEADERS) - len(values))
            extra_values = list(row[len(HEADERS):])
            if all(self._blank(value) for value in values) and all(
                self._blank(value) for value in extra_values
            ):
                continue
            if any(not self._blank(value) for value in extra_values):
                error(row_number, "columnas", "La fila contiene columnas adicionales.")
            day, order, exercise, sets, reps, weight, rir_rpe, rest, notes = values
            if not isinstance(day, str) or not day.strip():
                error(row_number, "Día", "Debe ser texto no vacío.")
            if not self._number(order) or int(order) != order or order <= 0:
                error(row_number, "Orden", "Debe ser un entero positivo.")
            if not isinstance(exercise, str) or exercise not in valid_names:
                error(row_number, "Ejercicio", "Debe coincidir exactamente con un ejercicio del catálogo.")
            if not self._number(sets) or int(sets) != sets or sets <= 0:
                error(row_number, "Series", "Debe ser un entero positivo.")
            if not self._number(reps) or int(reps) != reps or reps <= 0:
                error(row_number, "Repeticiones", "Debe ser un entero positivo.")
            if not self._number(weight) or weight < 0:
                error(row_number, "Peso (kg)", "Debe ser un número mayor o igual a cero.")
            if not self._blank(rir_rpe) and not self._number(rir_rpe):
                error(row_number, "RIR/RPE", "Debe ser un número.")
            if not self._blank(rest) and (
                not self._number(rest) or int(rest) != rest or rest < 0
            ):
                error(row_number, "Descanso (seg)", "Debe ser un entero mayor o igual a cero.")
            if not self._blank(notes) and not isinstance(notes, str):
                error(row_number, "Notas", "Debe ser texto.")
            if len(errors) == 0 or errors[-1]["row"] != row_number:
                parsed.append({
                    "day": day.strip(), "sort_order": int(order), "exercise_name": exercise,
                    "sets": int(sets), "repetitions": int(reps), "weight_kg": float(weight),
                    "rir_rpe": float(rir_rpe) if not self._blank(rir_rpe) else None,
                    "rest_seconds": int(rest) if not self._blank(rest) else None,
                    "notes": notes.strip() if isinstance(notes, str) and notes.strip() else None,
                })
        if errors:
            raise HTTPException(status_code=422, detail=errors)
        if not parsed:
            raise HTTPException(status_code=422, detail=[{
                "row": 0, "field": "rutina", "message": "El archivo no contiene ejercicios."
            }])
        try:
            version = await asyncio.to_thread(
                self.routines.activate_version, athlete_id, user.id, parsed
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail="No se pudo activar la rutina") from exc
        version_number = version.version_number if hasattr(version, "version_number") else version["version_number"]
        return RoutineImportResponse(version_number=version_number, imported_rows=len(parsed))


def get_routine_service() -> RoutineService:
    return RoutineService()
