import asyncio
import math
from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from app.repositories.exercise_repository import ExerciseRepository, get_exercise_repository
from app.repositories.personal_record_repository import (
    PersonalRecordRepository,
    get_personal_record_repository,
)
from app.repositories.routine_repository import RoutineRepository, get_routine_repository
from app.schemas.routine import AthleteRoutineSetsUpdateRequest
from app.utils.routine_parsing import (
    format_pr_notes,
    parse_athlete_repetitions,
    parse_coach_repetitions,
    sanitize_pr_exercise_name,
)


def iso_datetime(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


class RoutinePrSyncService:
    """Combina actualizaciones de series del atleta y sincroniza PRs por linaje."""

    def __init__(
        self,
        routine_repository: RoutineRepository | None = None,
        exercise_repository: ExerciseRepository | None = None,
        personal_record_repository: PersonalRecordRepository | None = None,
    ):
        self.routines = routine_repository or get_routine_repository()
        self.exercises = exercise_repository or get_exercise_repository()
        self.records = personal_record_repository or get_personal_record_repository()

    def merge_athlete_exercise_updates(
        self,
        active_exercises: list[dict[str, Any]],
        payload: AthleteRoutineSetsUpdateRequest,
    ) -> tuple[
        list[dict[str, Any]],
        list[tuple[Any, dict[str, Any], bool, bool]],
        int,
    ]:
        updates_by_id: dict[str, Any] = {}
        for item in payload.exercises:
            exercise_id = str(item.exercise_id)
            if exercise_id in updates_by_id:
                raise HTTPException(
                    status_code=422,
                    detail="No se puede repetir el mismo ejercicio en la actualización.",
                )
            updates_by_id[exercise_id] = item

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
                    new_set_details = (
                        self._validate_sets_for_completion(existing_details)
                        if effective_completed
                        else existing_details
                    )

                new_completed_at = (
                    (
                        iso_datetime(exercise.get("completed_at"))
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
                    "completed_at": iso_datetime(exercise.get("completed_at")),
                    "set_details": existing_details,
                })

        return merged_exercises, sync_candidates, len(updates_by_id)

    @staticmethod
    def _validate_sets_for_completion(
        existing_details: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        error_detail = (
            "Completa KG, repeticiones (valor único) y RPE (1-10) "
            "en todas las series antes de marcar como terminado."
        )
        if not existing_details:
            raise HTTPException(status_code=422, detail=error_detail)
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
                raise HTTPException(status_code=422, detail=error_detail) from exc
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
        return validated_sets

    async def sync_personal_records(
        self,
        user_id: str,
        version_id: Any,
        sync_candidates: list[tuple[Any, dict[str, Any], bool, bool]],
    ) -> int:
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
                            "user_id": user_id,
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
                            user_id,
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
                        user_id,
                        lineage_id,
                        [],
                    )
                except Exception as exc:
                    raise HTTPException(
                        status_code=503,
                        detail="No se pudieron limpiar los récords personales",
                    ) from exc

        return recorded_prs


def get_routine_pr_sync_service() -> RoutinePrSyncService:
    return RoutinePrSyncService()
