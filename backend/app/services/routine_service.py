import asyncio
import io
import math
import re
import unicodedata
from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from openpyxl import Workbook
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter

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
from app.utils.excel_utils import (
    ExcelLimitError,
    InvalidExcelError,
    read_xlsx_rows,
    sanitize_excel_cell,
)
from app.utils.routine_parsing import (
    format_pr_notes,
    parse_athlete_repetitions,
    parse_coach_repetitions,
    sanitize_pr_exercise_name,
)

MAX_WORKBOOK_BYTES = 5 * 1024 * 1024
LEGACY_HEADERS = [
    "Día", "Orden", "Ejercicio", "Series", "Repeticiones", "Peso (kg)",
    "RIR/RPE", "Descanso (seg)", "Notas",
]
BASE_HEADERS = [
    "Semana", "Día", "Sesión", "Entrada en calor", "Orden", "Ejercicio",
    "Descanso entre series (min)", "Notas",
]
DEFAULT_SET_COUNT = 5


def _set_headers(count: int) -> list[str]:
    return [
        header
        for set_number in range(1, count + 1)
        for header in (
            f"Serie {set_number} - KG",
            f"Serie {set_number} - Repeticiones",
            f"Serie {set_number} - RPE",
        )
    ]


HEADERS = BASE_HEADERS + _set_headers(DEFAULT_SET_COUNT)


class RoutineService:
    def __init__(
        self,
        routine_repository: RoutineRepository | None = None,
        trainer_repository: TrainerRepository | None = None,
        exercise_repository: ExerciseRepository | None = None,
        personal_record_repository: PersonalRecordRepository | None = None,
    ):
        self.routines = routine_repository or get_routine_repository()
        self.trainers = trainer_repository or get_trainer_repository()
        self.exercises = exercise_repository or get_exercise_repository()
        self.records = personal_record_repository or get_personal_record_repository()

    @staticmethod
    def _iso_datetime(value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value.isoformat()
        return str(value)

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
                "set_details": [
                    item.model_dump() for item in exercise.set_details
                ],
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
            raise HTTPException(status_code=503, detail="No se pudieron guardar los cambios de rutina") from exc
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

        updates_by_id: dict[str, Any] = {}
        for item in payload.exercises:
            exercise_id = str(item.exercise_id)
            if exercise_id in updates_by_id:
                raise HTTPException(
                    status_code=422,
                    detail="No se puede repetir el mismo ejercicio en la actualización.",
                )
            updates_by_id[exercise_id] = item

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

        active_ids = {
            str(exercise.get("id"))
            for exercise in active_exercises
            if exercise.get("id") is not None
        }
        if not set(updates_by_id).issubset(active_ids):
            raise HTTPException(
                status_code=422,
                detail="Uno o más ejercicios no pertenecen a tu rutina activa.",
            )

        merged_exercises: list[dict[str, Any]] = []
        sync_candidates: list[tuple[Any, dict[str, Any], bool, bool]] = []
        for exercise in active_exercises:
            exercise_id = (
                str(exercise.get("id")) if exercise.get("id") is not None else None
            )
            lineage_id = str(exercise.get("lineage_id") or uuid4())
            was_completed = exercise.get("completed_at") is not None
            raw_existing_details = exercise.get("set_details") or [
                {
                    "set_number": set_number,
                    "weight_kg": exercise.get("weight_kg"),
                    "repetitions": exercise["repetitions"],
                    "rir_rpe": exercise.get("rir_rpe"),
                }
                for set_number in range(1, exercise["sets"] + 1)
            ]
            existing_details = [
                item.model_dump() if hasattr(item, "model_dump") else dict(item)
                for item in raw_existing_details
            ]
            base_exercise = {
                "week_number": exercise.get("week_number") or 1,
                "day_number": exercise.get("day_number") or 1,
                "day": exercise["day"],
                "sort_order": exercise["sort_order"],
                "exercise_name": exercise["exercise_name"],
                "rest_seconds": exercise.get("rest_seconds"),
                "notes": exercise.get("notes"),
                "warmup_notes": exercise.get("warmup_notes"),
                "lineage_id": lineage_id,
            }
            if exercise_id in updates_by_id:
                item = updates_by_id[exercise_id]
                effective_completed = (
                    item.completed if item.completed is not None else was_completed
                )
                if item.set_details is not None:
                    if len(item.set_details) != len(existing_details):
                        raise HTTPException(
                            status_code=422,
                            detail="No puedes agregar ni quitar series de un ejercicio asignado.",
                        )
                    new_set_details: list[dict[str, Any]] = []
                    for idx, new_set in enumerate(item.set_details):
                        prev_set = existing_details[idx]
                        if prev_set.get("target_repetitions") is not None:
                            target_weight = prev_set.get("target_weight_kg")
                            target_reps = prev_set.get("target_repetitions")
                            target_rpe = prev_set.get("target_rir_rpe")
                        else:
                            target_weight = prev_set.get("weight_kg")
                            target_reps = prev_set.get("repetitions")
                            target_rpe = prev_set.get("rir_rpe")
                        new_set_details.append({
                            "set_number": new_set.set_number,
                            "weight_kg": float(new_set.weight_kg),
                            "repetitions": int(new_set.repetitions),
                            "rir_rpe": float(new_set.rir_rpe),
                            "target_weight_kg": target_weight,
                            "target_repetitions": target_reps,
                            "target_rir_rpe": target_rpe,
                        })
                else:
                    if effective_completed:
                        if not existing_details:
                            raise HTTPException(
                                status_code=422,
                                detail=(
                                    "Completa KG, repeticiones (valor único) y RPE (1-10) "
                                    "en todas las series antes de marcar como terminado."
                                ),
                            )
                        validated_sets: list[dict[str, Any]] = []
                        for s in existing_details:
                            w = s.get("weight_kg")
                            r = s.get("repetitions")
                            rpe = s.get("rir_rpe")
                            try:
                                if (
                                    w is None
                                    or isinstance(w, bool)
                                    or not math.isfinite(float(w))
                                    or float(w) < 0
                                ):
                                    raise ValueError("invalid weight")
                                parsed_rep = parse_athlete_repetitions(r)
                                if (
                                    rpe is None
                                    or isinstance(rpe, bool)
                                    or not math.isfinite(float(rpe))
                                    or float(rpe) < 1
                                    or float(rpe) > 10
                                ):
                                    raise ValueError("invalid rpe")
                            except ValueError as exc:
                                raise HTTPException(
                                    status_code=422,
                                    detail=(
                                        "Completa KG, repeticiones (valor único) y RPE (1-10) "
                                        "en todas las series antes de marcar como terminado."
                                    ),
                                ) from exc
                            if s.get("target_repetitions") is not None:
                                target_weight = s.get("target_weight_kg")
                                target_reps = s.get("target_repetitions")
                                target_rpe = s.get("target_rir_rpe")
                            else:
                                target_weight = float(w)
                                target_reps = parsed_rep
                                target_rpe = float(rpe)
                            validated_sets.append({
                                "set_number": s["set_number"],
                                "weight_kg": float(w),
                                "repetitions": parsed_rep,
                                "rir_rpe": float(rpe),
                                "target_weight_kg": target_weight,
                                "target_repetitions": target_reps,
                                "target_rir_rpe": target_rpe,
                            })
                        new_set_details = validated_sets
                    else:
                        new_set_details = existing_details

                new_completed_at = (
                    (
                        self._iso_datetime(exercise.get("completed_at"))
                        or datetime.now(timezone.utc).isoformat()
                    )
                    if effective_completed
                    else None
                )
                first_set = new_set_details[0] if new_set_details else {}
                root_reps = (
                    parse_coach_repetitions(first_set["repetitions"])[1]
                    if first_set.get("repetitions") is not None
                    else exercise["repetitions"]
                )
                merged_entry = {
                    **base_exercise,
                    "sets": len(new_set_details) if new_set_details else exercise["sets"],
                    "repetitions": root_reps,
                    "weight_kg": first_set.get("weight_kg"),
                    "rir_rpe": first_set.get("rir_rpe"),
                    "completed_at": new_completed_at,
                    "set_details": new_set_details,
                }
                merged_exercises.append(merged_entry)
                sync_candidates.append(
                    (item, merged_entry, was_completed, effective_completed)
                )
            else:
                first_existing = existing_details[0] if existing_details else {}
                root_reps = (
                    exercise["repetitions"]
                    if "repetitions" in exercise
                    else parse_coach_repetitions(first_existing.get("repetitions"))[1]
                )
                merged_exercises.append({
                    **base_exercise,
                    "sets": (
                        exercise["sets"]
                        if "sets" in exercise
                        else len(existing_details)
                    ),
                    "repetitions": root_reps,
                    "weight_kg": (
                        exercise["weight_kg"]
                        if "weight_kg" in exercise
                        else first_existing.get("weight_kg")
                    ),
                    "rir_rpe": (
                        exercise["rir_rpe"]
                        if "rir_rpe" in exercise
                        else first_existing.get("rir_rpe")
                    ),
                    "completed_at": self._iso_datetime(exercise.get("completed_at")),
                    "set_details": existing_details,
                })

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
        has_completed_candidates = any(
            effective_completed for _, _, _, effective_completed in sync_candidates
        )
        new_exercise_ids_by_lineage: dict[str, str] = {}
        catalog_ids_by_name: dict[str, str | None] = {}
        if has_completed_candidates:
            if version_id and hasattr(self.routines, "list_exercises_for_version"):
                try:
                    created_exercises = await asyncio.to_thread(
                        self.routines.list_exercises_for_version, str(version_id)
                    )
                    for row in created_exercises or []:
                        if row.get("lineage_id") and row.get("id"):
                            new_exercise_ids_by_lineage[str(row["lineage_id"])] = str(
                                row["id"]
                            )
                except Exception:
                    new_exercise_ids_by_lineage = {}

            try:
                catalog = await asyncio.to_thread(self.exercises.list_catalog)
                for catalog_ex in catalog or []:
                    name = getattr(catalog_ex, "name", None)
                    ex_id = getattr(catalog_ex, "id", None)
                    if isinstance(name, str) and name.strip():
                        catalog_ids_by_name[name.strip().casefold()] = (
                            str(ex_id) if ex_id is not None else None
                        )
            except Exception:
                catalog_ids_by_name = {}

        recorded_prs = 0
        for item, merged_entry, was_completed, effective_completed in sync_candidates:
            lineage_id = merged_entry["lineage_id"]
            if effective_completed:
                best_by_reps: dict[int, dict[str, Any]] = {}
                for s in merged_entry["set_details"]:
                    w = s.get("weight_kg")
                    if w is None or float(w) <= 0:
                        continue
                    reps = int(s["repetitions"])
                    rpe = (
                        float(s["rir_rpe"])
                        if s.get("rir_rpe") is not None
                        else 0.0
                    )
                    current_best = best_by_reps.get(reps)
                    if current_best is None:
                        best_by_reps[reps] = s
                    else:
                        best_w = float(current_best["weight_kg"])
                        best_rpe = (
                            float(current_best["rir_rpe"])
                            if current_best.get("rir_rpe") is not None
                            else 0.0
                        )
                        if (float(w), rpe) > (best_w, best_rpe):
                            best_by_reps[reps] = s

                clean_name = sanitize_pr_exercise_name(merged_entry["exercise_name"])
                if clean_name is not None:
                    completed_at_str = merged_entry.get("completed_at")
                    if completed_at_str:
                        try:
                            record_date = datetime.fromisoformat(completed_at_str).date()
                        except ValueError:
                            record_date = date.today()
                    else:
                        record_date = date.today()
                    catalog_exercise_id = catalog_ids_by_name.get(clean_name.casefold())
                    routine_ex_id = new_exercise_ids_by_lineage.get(lineage_id)
                    pr_records = [
                        {
                            "user_id": user.id,
                            "exercise_name": clean_name,
                            "exercise_id": catalog_exercise_id,
                            "routine_exercise_id": routine_ex_id,
                            "routine_exercise_lineage_id": lineage_id,
                            "weight_kg": float(best_set["weight_kg"]),
                            "reps": reps,
                            "record_date": record_date,
                            "notes": format_pr_notes(
                                merged_entry,
                                (
                                    float(best_set["rir_rpe"])
                                    if best_set.get("rir_rpe") is not None
                                    else None
                                ),
                            ),
                        }
                        for reps, best_set in sorted(best_by_reps.items())
                    ]
                    try:
                        await asyncio.to_thread(
                            self.records.replace_by_routine_lineage,
                            user.id,
                            lineage_id,
                            pr_records,
                        )
                    except Exception as exc:
                        raise HTTPException(
                            status_code=503,
                            detail="No se pudieron sincronizar los récords personales",
                        ) from exc
                    recorded_prs += len(pr_records)
            elif was_completed or item.completed is False:
                try:
                    await asyncio.to_thread(
                        self.records.replace_by_routine_lineage,
                        user.id,
                        lineage_id,
                        [],
                    )
                except Exception as exc:
                    raise HTTPException(
                        status_code=503,
                        detail="No se pudieron limpiar los récords personales",
                    ) from exc

        version_number = (
            version.version_number
            if hasattr(version, "version_number")
            else version["version_number"]
        )
        return RoutineSaveResponse(
            version_number=version_number,
            updated_rows=len(updates_by_id),
            recorded_prs=recorded_prs,
        )

    @staticmethod
    def _build_export_workbook(catalog: list[Any], routine: Any) -> bytes:
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Rutina"
        catalog_sheet = workbook.create_sheet("Catalogo_Ejercicios")
        catalog_sheet.append(["Ejercicio"])
        for exercise in catalog:
            catalog_sheet.append([sanitize_excel_cell(exercise.name)])
        routine_data = routine.model_dump() if hasattr(routine, "model_dump") else routine
        exercises = routine_data["exercises"] if routine_data else []
        set_count = max(
            DEFAULT_SET_COUNT,
            max(
                (
                    len(item.get("set_details") or [])
                    for item in exercises
                ),
                default=0,
            ),
        )
        headers = BASE_HEADERS + _set_headers(set_count)
        sheet.append(headers)
        catalog_end = max(2, len(catalog) + 1)
        validation = DataValidation(
            type="list",
            formula1=f'=INDIRECT("\'Catalogo_Ejercicios\'!$A$2:$A${catalog_end}")',
            allow_blank=False,
        )
        sheet.add_data_validation(validation)
        validation.add("F2:F1048576")
        for item in exercises:
            set_details = item.get("set_details") or [
                {
                    "set_number": set_number,
                    "weight_kg": item.get("weight_kg"),
                    "repetitions": item["repetitions"],
                    "rir_rpe": item.get("rir_rpe"),
                }
                for set_number in range(1, item["sets"] + 1)
            ]
            set_values: list[Any] = []
            for set_number in range(1, set_count + 1):
                detail = next(
                    (
                        value for value in set_details
                        if value["set_number"] == set_number
                    ),
                    None,
                )
                raw_reps = detail.get("repetitions") if detail else None
                safe_reps = (
                    sanitize_excel_cell(raw_reps)
                    if isinstance(raw_reps, str)
                    else raw_reps
                )
                set_values.extend([
                    detail.get("weight_kg") if detail else None,
                    safe_reps,
                    detail.get("rir_rpe") if detail else None,
                ])
            sheet.append([
                item.get("week_number", 1),
                item.get("day_number", 1),
                sanitize_excel_cell(item["day"]),
                sanitize_excel_cell(item.get("warmup_notes")),
                item["sort_order"],
                sanitize_excel_cell(item["exercise_name"]),
                item.get("rest_seconds") / 60 if item.get("rest_seconds") is not None else None,
                sanitize_excel_cell(item.get("notes")),
                *set_values,
            ])
        rep_columns = [
            len(BASE_HEADERS) + (set_number - 1) * 3 + 2
            for set_number in range(1, set_count + 1)
        ]
        max_format_row = max(len(exercises) + 1, 2)
        for rep_col in rep_columns:
            col_letter = get_column_letter(rep_col)
            sheet.column_dimensions[col_letter].number_format = "@"
            for row_idx in range(2, max_format_row + 1):
                sheet.cell(row=row_idx, column=rep_col).number_format = "@"
        for column_number, header in enumerate(headers, start=1):
            sheet.column_dimensions[get_column_letter(column_number)].width = max(
                16, min(len(header) + 2, 28)
            )
        output = io.BytesIO()
        workbook.save(output)
        return output.getvalue()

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
        workbook_bytes = await asyncio.to_thread(self._build_export_workbook, catalog, routine)
        filename = f"rutina_{self._safe_name(athlete['first_name'] + ' ' + athlete['last_name'])}_{datetime.now(timezone.utc):%Y-%m-%d}.xlsx"
        return workbook_bytes, filename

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

    @classmethod
    def _trim_trailing_blanks(cls, values: list[Any]) -> list[Any]:
        while values and cls._blank(values[-1]):
            values.pop()
        return values

    @staticmethod
    def _normalized_label(value: Any) -> str:
        if not isinstance(value, str):
            return ""
        normalized = unicodedata.normalize("NFKD", value)
        normalized = normalized.encode("ascii", "ignore").decode("ascii").lower()
        return re.sub(r"\s+", " ", normalized).strip()

    @classmethod
    def _rest_minutes(cls, value: Any) -> float | None:
        if cls._blank(value):
            return None
        if cls._number(value):
            return float(value)
        if isinstance(value, str):
            match = re.fullmatch(
                r"\s*(\d+(?:[.,]\d+)?)\s*(?:['’]|min(?:utos?)?)?\s*",
                value,
                re.IGNORECASE,
            )
            if match:
                return float(match.group(1).replace(",", "."))
        return None

    @staticmethod
    def _set_header_count(headers: list[Any]) -> int | None:
        if headers[:len(BASE_HEADERS)] != BASE_HEADERS:
            return None
        set_headers = headers[len(BASE_HEADERS):]
        if not set_headers or len(set_headers) % 3 != 0:
            return None
        set_count = len(set_headers) // 3
        return set_count if set_headers == _set_headers(set_count) else None

    @classmethod
    def _parse_legacy_rows(
        cls, rows: list[tuple], valid_names: set[str]
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        parsed: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        day_numbers: dict[str, int] = {}

        def error(row_number: int, field: str, message: str):
            errors.append({"row": row_number, "field": field, "message": message})

        for row_number, row in enumerate(rows, start=2):
            values = list(row[:len(LEGACY_HEADERS)])
            values += [None] * (len(LEGACY_HEADERS) - len(values))
            extra_values = list(row[len(LEGACY_HEADERS):])
            if all(cls._blank(value) for value in values + extra_values):
                continue
            row_error_start = len(errors)
            if any(not cls._blank(value) for value in extra_values):
                error(row_number, "columnas", "La fila contiene columnas adicionales.")
            day, order, exercise, sets, reps, weight, rir_rpe, rest, notes = values
            if not isinstance(day, str) or not day.strip():
                error(row_number, "Día", "Debe ser texto no vacío.")
            if not cls._number(order) or int(order) != order or order <= 0:
                error(row_number, "Orden", "Debe ser un entero positivo.")
            if not isinstance(exercise, str) or exercise not in valid_names:
                error(row_number, "Ejercicio", "Debe coincidir exactamente con un ejercicio del catálogo.")
            if not cls._number(sets) or int(sets) != sets or sets <= 0:
                error(row_number, "Series", "Debe ser un entero positivo.")
            if not cls._number(reps) or int(reps) != reps or reps <= 0:
                error(row_number, "Repeticiones", "Debe ser un entero positivo.")
            if not cls._number(weight) or weight < 0:
                error(row_number, "Peso (kg)", "Debe ser un número mayor o igual a cero.")
            if not cls._blank(rir_rpe) and not cls._number(rir_rpe):
                error(row_number, "RIR/RPE", "Debe ser un número.")
            if not cls._blank(rest) and (
                not cls._number(rest) or int(rest) != rest or rest < 0
            ):
                error(row_number, "Descanso (seg)", "Debe ser un entero mayor o igual a cero.")
            if not cls._blank(notes) and not isinstance(notes, str):
                error(row_number, "Notas", "Debe ser texto.")
            if len(errors) != row_error_start:
                continue
            day_key = day.strip().casefold()
            day_numbers.setdefault(day_key, len(day_numbers) + 1)
            set_details = [
                {
                    "set_number": set_number,
                    "weight_kg": float(weight),
                    "repetitions": int(reps),
                    "rir_rpe": float(rir_rpe) if not cls._blank(rir_rpe) else None,
                }
                for set_number in range(1, int(sets) + 1)
            ]
            parsed.append({
                "week_number": 1,
                "day_number": day_numbers[day_key],
                "day": day.strip(),
                "sort_order": int(order),
                "exercise_name": exercise,
                "sets": int(sets),
                "repetitions": int(reps),
                "weight_kg": float(weight),
                "rir_rpe": float(rir_rpe) if not cls._blank(rir_rpe) else None,
                "rest_seconds": int(rest) if not cls._blank(rest) else None,
                "notes": notes.strip() if isinstance(notes, str) and notes.strip() else None,
                "warmup_notes": None,
                "set_details": set_details,
            })
        return parsed, errors

    @classmethod
    def _parse_structured_rows(
        cls,
        rows: list[tuple],
        set_count: int,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        parsed: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        base_count = len(BASE_HEADERS)
        sessions: dict[tuple[int, int], tuple[str, str | None]] = {}

        def error(row_number: int, field: str, message: str):
            errors.append({"row": row_number, "field": field, "message": message})

        for row_number, row in enumerate(rows, start=2):
            values = list(row[:base_count + set_count * 3])
            values += [None] * (base_count + set_count * 3 - len(values))
            extra_values = list(row[base_count + set_count * 3:])
            if all(cls._blank(value) for value in values + extra_values):
                continue
            row_error_start = len(errors)
            if any(not cls._blank(value) for value in extra_values):
                error(row_number, "columnas", "La fila contiene columnas adicionales.")

            week_number, day_number, day, warmup_notes, order, exercise, rest, notes = values[:base_count]
            for value, field in ((week_number, "Semana"), (day_number, "Día"), (order, "Orden")):
                if not cls._number(value) or int(value) != value or value <= 0:
                    error(row_number, field, "Debe ser un entero positivo.")
            if not isinstance(day, str) or not day.strip():
                error(row_number, "Sesión", "Debe ser texto no vacío.")
            if not cls._blank(warmup_notes) and not isinstance(warmup_notes, str):
                error(row_number, "Entrada en calor", "Debe ser texto.")
            if not isinstance(exercise, str) or not exercise.strip():
                error(row_number, "Ejercicio", "Debe ser texto no vacío.")
            rest_minutes = cls._rest_minutes(rest)
            if not cls._blank(rest) and (rest_minutes is None or rest_minutes < 0):
                error(
                    row_number,
                    "Descanso entre series (min)",
                    "Debe ser un número mayor o igual a cero.",
                )
            elif rest_minutes is not None and not math.isclose(
                rest_minutes * 60, round(rest_minutes * 60), abs_tol=1e-8
            ):
                error(
                    row_number,
                    "Descanso entre series (min)",
                    "El descanso debe equivaler a una cantidad entera de segundos.",
                )
            if not cls._blank(notes) and not isinstance(notes, str):
                error(row_number, "Notas", "Debe ser texto.")

            set_details: list[dict[str, Any]] = []
            found_empty_set = False
            set_values = values[base_count:]
            for set_number in range(1, set_count + 1):
                weight, repetitions, rir_rpe = set_values[(set_number - 1) * 3:set_number * 3]
                if all(cls._blank(value) for value in (weight, repetitions, rir_rpe)):
                    found_empty_set = True
                    continue
                if found_empty_set:
                    error(
                        row_number,
                        f"Serie {set_number}",
                        "No puede haber una serie cargada después de una serie vacía.",
                    )
                valid_set = True
                parsed_weight: float | None = None
                if not cls._blank(weight):
                    if not cls._number(weight) or weight < 0:
                        error(row_number, f"Serie {set_number} - KG", "Debe ser un número mayor o igual a cero.")
                        valid_set = False
                    else:
                        parsed_weight = float(weight)

                parsed_reps: int | str | None = None
                if cls._blank(repetitions):
                    error(row_number, f"Serie {set_number} - Repeticiones", "Las repeticiones son obligatorias.")
                    valid_set = False
                else:
                    try:
                        parsed_reps, _ = parse_coach_repetitions(repetitions)
                    except ValueError as exc:
                        error(row_number, f"Serie {set_number} - Repeticiones", str(exc))
                        valid_set = False

                parsed_rpe: float | None = None
                if not cls._blank(rir_rpe):
                    if not cls._number(rir_rpe) or rir_rpe < 1 or rir_rpe > 10:
                        error(row_number, f"Serie {set_number} - RPE", "Debe ser un número entre 1 y 10.")
                        valid_set = False
                    else:
                        parsed_rpe = float(rir_rpe)

                if valid_set and parsed_reps is not None:
                    set_details.append({
                        "set_number": set_number,
                        "weight_kg": parsed_weight,
                        "repetitions": parsed_reps,
                        "rir_rpe": parsed_rpe,
                    })
            if not set_details:
                error(row_number, "Series", "Debe cargar al menos una serie completa.")
            if len(errors) != row_error_start:
                continue
            session_key = (int(week_number), int(day_number))
            session_name = day.strip()
            clean_warmup = (
                warmup_notes.strip()
                if isinstance(warmup_notes, str) and warmup_notes.strip()
                else None
            )
            previous_session = sessions.get(session_key)
            if previous_session and previous_session[0].casefold() != session_name.casefold():
                error(
                    row_number,
                    "Sesión",
                    "El nombre de sesión debe ser igual en todas las filas del mismo día.",
                )
            if (
                previous_session
                and previous_session[1]
                and clean_warmup
                and previous_session[1] != clean_warmup
            ):
                error(
                    row_number,
                    "Entrada en calor",
                    "La entrada en calor debe ser igual en todas las filas del mismo día.",
                )
            if len(errors) != row_error_start:
                continue
            sessions[session_key] = (
                session_name,
                clean_warmup or (previous_session[1] if previous_session else None),
            )

            first_set = set_details[0]
            _, first_reps_min = parse_coach_repetitions(first_set["repetitions"])
            parsed.append({
                "week_number": int(week_number),
                "day_number": int(day_number),
                "day": day.strip(),
                "warmup_notes": clean_warmup,
                "sort_order": int(order),
                "exercise_name": exercise.strip(),
                "sets": len(set_details),
                "repetitions": first_reps_min,
                "weight_kg": first_set["weight_kg"],
                "rir_rpe": first_set["rir_rpe"],
                "rest_seconds": (
                    round(rest_minutes * 60) if rest_minutes is not None else None
                ),
                "notes": notes.strip() if isinstance(notes, str) and notes.strip() else None,
                "set_details": set_details,
            })
        for exercise in parsed:
            session = sessions.get(
                (exercise["week_number"], exercise["day_number"])
            )
            if session:
                exercise["warmup_notes"] = session[1]
        return parsed, errors

    @classmethod
    def _visual_header(
        cls, rows: list[tuple], row_index: int
    ) -> tuple[int, int, list[tuple[int, int]], int] | None:
        cells = list(rows[row_index])
        labels = [cls._normalized_label(value) for value in cells]
        rest_column = next(
            (
                index for index, label in enumerate(labels)
                if "descanso" in label and "serie" in label
            ),
            None,
        )
        order_column = next(
            (
                index for index, label in enumerate(labels)
                if "orden" in label and "ejercicio" in label
            ),
            None,
        )
        groups: list[tuple[int, int]] = []
        for column, label in enumerate(labels):
            match = re.fullmatch(r"serie\s*(\d+)", label)
            if match:
                groups.append((int(match.group(1)), column))
        groups.sort()
        if (
            rest_column is None
            or order_column is None
            or not groups
            or [number for number, _ in groups] != list(range(1, len(groups) + 1))
        ):
            return None

        for subheader_index in range(row_index + 1, min(row_index + 4, len(rows))):
            subheaders = [
                cls._normalized_label(value) for value in rows[subheader_index]
            ]
            valid_groups = all(
                start + 2 < len(subheaders)
                and subheaders[start] in {"kg", "kilos"}
                and subheaders[start + 1] in {"repeticiones", "reps"}
                and subheaders[start + 2] in {"rpe", "rir"}
                for _, start in groups
            )
            if valid_groups:
                return rest_column, order_column, groups, subheader_index
        return None

    @classmethod
    def _parse_visual_rows(
        cls, rows: list[tuple]
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        source_rows: list[tuple[int, list[Any]]] = []
        errors: list[dict[str, Any]] = []
        active_week: int | None = None
        active_day: int | None = None
        active_warmup: str | None = None
        active_session: tuple[str, int, int, list[tuple[int, int]]] | None = None
        max_set_count = 0
        recognized_headers = 0

        def error(row_number: int, field: str, message: str):
            errors.append({"row": row_number, "field": field, "message": message})

        for row_index, row in enumerate(rows):
            values = list(row)
            normalized_values = [cls._normalized_label(value) for value in values]
            week_value = next(
                (
                    int(match.group(1))
                    for label in normalized_values
                    if (match := re.search(r"\bsemana\s*(\d+)\b", label))
                ),
                None,
            )
            day_value = next(
                (
                    int(match.group(1))
                    for label in normalized_values
                    if (match := re.search(r"\bdia\s*(\d+)\b", label))
                ),
                None,
            )
            if week_value is not None and week_value != active_week:
                active_week = week_value
                active_day = None
                active_warmup = None
                active_session = None
            if day_value is not None and day_value != active_day:
                active_day = day_value
                active_warmup = None
                active_session = None

            for value in values:
                label = cls._normalized_label(value)
                if label.startswith("entrada en calor"):
                    raw = value.strip()
                    after_label = raw.split(":", maxsplit=1)
                    active_warmup = (
                        after_label[1].strip()
                        if len(after_label) == 2 and after_label[1].strip()
                        else None
                    )

            visual_header = cls._visual_header(rows, row_index)
            if visual_header is not None:
                recognized_headers += 1
                rest_column, order_column, groups, _ = visual_header
                exercise_column = order_column + 1
                session_name = (
                    values[exercise_column]
                    if exercise_column < len(values)
                    else None
                )
                if not isinstance(session_name, str) or not session_name.strip():
                    error(row_index + 1, "Sesión", "No se encontró el nombre de la sesión.")
                    active_session = None
                    continue
                active_session = (
                    session_name.strip(),
                    rest_column,
                    order_column,
                    groups,
                )
                max_set_count = max(max_set_count, len(groups))
                continue

            if active_session is None:
                continue
            session_name, rest_column, order_column, groups = active_session
            exercise_column = order_column + 1
            exercise = values[exercise_column] if exercise_column < len(values) else None
            if cls._blank(exercise):
                continue
            if active_week is None or active_day is None:
                error(
                    row_index + 1,
                    "Semana/Día",
                    "El ejercicio debe estar dentro de una sección de semana y día.",
                )
                continue
            rest = values[rest_column] if rest_column < len(values) else None
            order = values[order_column] if order_column < len(values) else None
            set_values: list[Any] = []
            for _, start in groups:
                set_values.extend(
                    values[start:start + 3] + [None] * max(0, start + 3 - len(values))
                )
            normalized = [
                active_week,
                active_day,
                session_name,
                active_warmup,
                order,
                exercise,
                rest,
                None,
                *set_values,
            ]
            source_rows.append((row_index + 1, normalized))

        if not recognized_headers:
            return [], [{
                "row": 1,
                "field": "encabezados",
                "message": (
                    "No se reconoció la estructura visual. Se esperan secciones "
                    "SEMANA/DÍA y columnas de descanso, orden y series."
                ),
            }]
        if not max_set_count:
            return [], errors

        normalized_rows: list[tuple] = []
        for row_number, values in source_rows:
            values.extend([None] * (len(BASE_HEADERS) + max_set_count * 3 - len(values)))
            while len(normalized_rows) < row_number - 2:
                normalized_rows.append(())
            normalized_rows.append(tuple(values))
        parsed, parse_errors = cls._parse_structured_rows(
            normalized_rows, max_set_count
        )
        return parsed, errors + parse_errors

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
        headers = self._trim_trailing_blanks(list(rows[0])) if rows else []
        has_visual_week = any(
            re.search(r"\bsemana\s*\d+\b", self._normalized_label(value))
            for row in rows
            for value in row
        )
        if not headers and not has_visual_week:
            raise HTTPException(status_code=422, detail=[{
                "row": 1, "field": "encabezados",
                "message": "El archivo no contiene encabezados de rutina.",
            }])
        is_legacy = headers == LEGACY_HEADERS
        set_count = self._set_header_count(headers)
        is_visual = not is_legacy and set_count is None
        if is_visual and not has_visual_week:
            expected = ", ".join(BASE_HEADERS + _set_headers(DEFAULT_SET_COUNT))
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
            parsed, errors = self._parse_legacy_rows(rows[1:], valid_names)
        else:
            if is_visual:
                parsed, errors = self._parse_visual_rows(rows)
            else:
                if set_count is None:
                    raise HTTPException(
                        status_code=422,
                        detail=[{
                            "row": 1,
                            "field": "encabezados",
                            "message": "No se pudo determinar la estructura de series del archivo.",
                        }],
                    )
                parsed, errors = self._parse_structured_rows(
                    rows[1:], set_count
                )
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
