import asyncio
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, UploadFile

from app.repositories.exercise_repository import ExerciseRepository, get_exercise_repository
from app.repositories.personal_record_repository import (
    PersonalRecordRepository,
    get_personal_record_repository,
)
from app.repositories.routine_repository import (
    RoutineRepository,
    RoutineVersionConflictError,
    get_routine_repository,
)
from app.repositories.trainer_repository import TrainerRepository, get_trainer_repository
from app.schemas.routine import (
    AthleteRoutineSetsUpdateRequest,
    RoutineImportResponse,
    RoutineSaveResponse,
    RoutineUpdateRequest,
)
from app.schemas.user import UserProfileResponse
from app.services.routine_pr_sync_service import RoutinePrSyncService, iso_datetime
from app.utils.excel_utils import ExcelLimitError, InvalidExcelError, read_xlsx_rows
from app.utils.routine_parsing import parse_coach_repetitions
from app.utils.routine_workbook import (
    BASE_HEADERS,
    DEFAULT_SET_COUNT,
    HEADERS,
    LEGACY_HEADERS,
    MAX_WORKBOOK_BYTES,
    build_routine_export_workbook,
    detect_set_header_count,
    has_visual_week_marker,
    parse_legacy_routine_rows,
    parse_structured_routine_rows,
    parse_visual_routine_rows,
    safe_athlete_filename_slug,
    set_headers,
    trim_trailing_blanks,
)

__all__ = [
    "BASE_HEADERS",
    "DEFAULT_SET_COUNT",
    "HEADERS",
    "LEGACY_HEADERS",
    "MAX_WORKBOOK_BYTES",
    "RoutineService",
    "get_routine_service",
]


class RoutineService:
    _iso_datetime = staticmethod(iso_datetime)
    _build_export_workbook = staticmethod(build_routine_export_workbook)
    _safe_name = staticmethod(safe_athlete_filename_slug)

    def __init__(
        self,
        routine_repository: RoutineRepository | None = None,
        trainer_repository: TrainerRepository | None = None,
        exercise_repository: ExerciseRepository | None = None,
        personal_record_repository: PersonalRecordRepository | None = None,
        pr_sync_service: RoutinePrSyncService | None = None,
    ):
        self.routines = routine_repository or get_routine_repository()
        self.trainers = trainer_repository or get_trainer_repository()
        self.exercises = exercise_repository or get_exercise_repository()
        self.records = personal_record_repository or get_personal_record_repository()
        self.pr_sync = pr_sync_service or RoutinePrSyncService(
            routine_repository=self.routines,
            exercise_repository=self.exercises,
            personal_record_repository=self.records,
        )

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

    async def update_active(
        self,
        user: UserProfileResponse,
        athlete_id: str,
        payload: RoutineUpdateRequest,
    ) -> RoutineSaveResponse:
        await self._authorize(user, athlete_id)
        try:
            active = await asyncio.to_thread(self.routines.active_routine, athlete_id)
        except Exception as exc:
            raise HTTPException(status_code=503, detail="No se pudo cargar la rutina activa") from exc
        if active is None:
            raise HTTPException(status_code=404, detail="No hay una rutina activa para editar")
        active_id = active.id if hasattr(active, "id") else active.get("id")
        expected_version_id = str(payload.expected_version_id)
        if str(active_id) != expected_version_id:
            raise HTTPException(
                status_code=409,
                detail="La rutina cambió desde que la abriste. Actualiza la pantalla antes de guardar.",
            )

        raw_existing = (
            active.exercises
            if hasattr(active, "exercises")
            else active.get("exercises") or []
        )
        existing_by_id: dict[str, dict[str, Any]] = {}
        for item in raw_existing:
            item_dict = item.model_dump() if hasattr(item, "model_dump") else dict(item)
            if item_dict.get("id") is not None:
                existing_by_id[str(item_dict["id"])] = item_dict

        parsed: list[dict[str, Any]] = []
        session_names: dict[tuple[int, int], str] = {}
        warmups: dict[tuple[int, int], str | None] = {}
        for exercise in payload.exercises:
            day = exercise.day.strip()
            exercise_name = exercise.exercise_name.strip()
            if not day:
                raise HTTPException(status_code=422, detail="El nombre del día/sesión es obligatorio.")
            if not exercise_name:
                raise HTTPException(status_code=422, detail="El nombre del ejercicio es obligatorio.")
            session_key = (exercise.week_number, exercise.day_number)
            session_name = session_names.setdefault(session_key, day)
            if session_name.casefold() != day.casefold():
                raise HTTPException(
                    status_code=422,
                    detail="El nombre de sesión debe ser igual en todas las filas del mismo día.",
                )
            clean_warmup = (
                exercise.warmup_notes.strip()
                if exercise.warmup_notes and exercise.warmup_notes.strip()
                else None
            )
            if session_key in warmups and warmups[session_key] and clean_warmup:
                if warmups[session_key] != clean_warmup:
                    raise HTTPException(
                        status_code=422,
                        detail="La entrada en calor debe ser igual en todas las filas del mismo día.",
                    )
            if clean_warmup:
                warmups[session_key] = clean_warmup
            else:
                warmups.setdefault(session_key, None)

            first_set = exercise.set_details[0]
            _, first_reps_min = parse_coach_repetitions(first_set.repetitions)
            existing = (
                existing_by_id.get(str(exercise.id))
                if exercise.id is not None
                else None
            )
            lineage_id = (
                str(existing["lineage_id"])
                if existing and existing.get("lineage_id")
                else str(uuid4())
            )
            completed_at = (
                self._iso_datetime(existing.get("completed_at"))
                if existing
                else None
            )
            parsed.append({
                "week_number": exercise.week_number,
                "day_number": exercise.day_number,
                "day": day,
                "sort_order": exercise.sort_order,
                "exercise_name": exercise_name,
                "sets": len(exercise.set_details),
                "repetitions": first_reps_min,
                "weight_kg": first_set.weight_kg,
                "rir_rpe": first_set.rir_rpe,
                "rest_seconds": exercise.rest_seconds,
                "notes": exercise.notes.strip() if exercise.notes else None,
                "warmup_notes": clean_warmup,
                "lineage_id": lineage_id,
                "completed_at": completed_at,
                "set_details": [item.model_dump() for item in exercise.set_details],
            })

        for exercise in parsed:
            exercise["warmup_notes"] = warmups.get(
                (exercise["week_number"], exercise["day_number"])
            )

        try:
            version = await asyncio.to_thread(
                self.routines.activate_version_if_current,
                athlete_id,
                user.id,
                expected_version_id,
                parsed,
            )
        except RoutineVersionConflictError as exc:
            raise HTTPException(
                status_code=409,
                detail="La rutina cambió mientras la editabas. Actualiza la pantalla antes de guardar.",
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=503, detail="No se pudieron guardar los cambios de rutina"
            ) from exc
        version_number = (
            version.version_number
            if hasattr(version, "version_number")
            else version["version_number"]
        )
        return RoutineSaveResponse(
            version_number=version_number,
            updated_rows=len(parsed),
        )

    async def update_active_sets(
        self,
        user: UserProfileResponse,
        payload: AthleteRoutineSetsUpdateRequest,
    ) -> RoutineSaveResponse:
        if user.role != "athlete":
            raise HTTPException(
                status_code=403,
                detail="Solo un atleta puede editar las series de su rutina",
            )
        try:
            active = await asyncio.to_thread(self.routines.active_routine, user.id)
        except Exception as exc:
            raise HTTPException(
                status_code=503, detail="No se pudo cargar la rutina activa"
            ) from exc
        if active is None:
            raise HTTPException(
                status_code=404, detail="No hay una rutina activa para editar"
            )
        active_id = active.id if hasattr(active, "id") else active.get("id")
        expected_version_id = str(payload.expected_version_id)
        if str(active_id) != expected_version_id:
            raise HTTPException(
                status_code=409,
                detail="La rutina cambió desde que la abriste. Actualiza la pantalla antes de guardar.",
            )

        raw_exercises = (
            active.exercises
            if hasattr(active, "exercises")
            else active.get("exercises") or []
        )
        active_exercises = [
            item.model_dump() if hasattr(item, "model_dump") else dict(item)
            for item in raw_exercises
        ]
        if not active_exercises:
            raise HTTPException(
                status_code=404, detail="No hay una rutina activa para editar"
            )

        merged_exercises, sync_candidates, updated_rows = (
            self.pr_sync.merge_athlete_exercise_updates(active_exercises, payload)
        )

        try:
            version = await asyncio.to_thread(
                self.routines.activate_version_if_current,
                user.id,
                user.id,
                expected_version_id,
                merged_exercises,
            )
        except RoutineVersionConflictError as exc:
            raise HTTPException(
                status_code=409,
                detail="La rutina cambió mientras la editabas. Actualiza la pantalla antes de guardar.",
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=503, detail="No se pudieron guardar los cambios de rutina"
            ) from exc

        version_id = version.id if hasattr(version, "id") else version.get("id")
        recorded_prs = await self.pr_sync.sync_personal_records(
            user.id, version_id, sync_candidates
        )

        version_number = (
            version.version_number
            if hasattr(version, "version_number")
            else version["version_number"]
        )
        return RoutineSaveResponse(
            version_number=version_number,
            updated_rows=updated_rows,
            recorded_prs=recorded_prs,
        )

    async def export(self, user: UserProfileResponse, athlete_id: str) -> tuple[bytes, str]:
        await self._authorize(user, athlete_id)
        try:
            catalog, routine, athlete = await asyncio.gather(
                asyncio.to_thread(self.exercises.list_catalog),
                asyncio.to_thread(self.routines.active_routine, athlete_id),
                asyncio.to_thread(self.trainers.get_profile, athlete_id),
            )
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail="No se pudo cargar el catálogo, rutina o perfil",
            ) from exc
        if not athlete:
            raise HTTPException(status_code=404, detail="Atleta no encontrado")
        workbook_bytes = await asyncio.to_thread(
            self._build_export_workbook, catalog, routine
        )
        filename = (
            f"rutina_{self._safe_name(athlete['first_name'] + ' ' + athlete['last_name'])}"
            f"_{datetime.now(timezone.utc):%Y-%m-%d}.xlsx"
        )
        return workbook_bytes, filename

    async def import_file(
        self, user: UserProfileResponse, athlete_id: str, upload: UploadFile
    ) -> RoutineImportResponse:
        await self._authorize(user, athlete_id)
        data = await upload.read(MAX_WORKBOOK_BYTES + 1)
        if len(data) > MAX_WORKBOOK_BYTES:
            raise HTTPException(status_code=413, detail="El archivo supera el límite de 5 MB")
        try:
            rows = await asyncio.to_thread(read_xlsx_rows, data)
        except ExcelLimitError as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except InvalidExcelError as exc:
            raise HTTPException(status_code=422, detail="El archivo no es un XLSX válido") from exc
        headers = trim_trailing_blanks(list(rows[0])) if rows else []
        has_visual_week = has_visual_week_marker(rows)
        if not headers and not has_visual_week:
            raise HTTPException(status_code=422, detail=[{
                "row": 1, "field": "encabezados",
                "message": "El archivo no contiene encabezados de rutina.",
            }])
        is_legacy = headers == LEGACY_HEADERS
        set_count = detect_set_header_count(headers)
        is_visual = not is_legacy and set_count is None
        if is_visual and not has_visual_week:
            expected = ", ".join(BASE_HEADERS + set_headers(DEFAULT_SET_COUNT))
            raise HTTPException(status_code=422, detail=[{
                "row": 1, "field": "encabezados",
                "message": (
                    "Se requieren columnas de semana, día, sesión, orden y ejercicio, "
                    f"seguidas por grupos KG/Repeticiones/RPE. Plantilla: {expected}"
                ),
            }])
        if is_legacy:
            try:
                catalog = await asyncio.to_thread(self.exercises.list_catalog)
            except Exception as exc:
                raise HTTPException(status_code=503, detail="No se pudo consultar el catálogo real") from exc
            valid_names = {exercise.name for exercise in catalog}
            parsed, errors = parse_legacy_routine_rows(rows[1:], valid_names)
        elif is_visual:
            parsed, errors = parse_visual_routine_rows(rows)
        else:
            parsed, errors = parse_structured_routine_rows(rows[1:], set_count)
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
