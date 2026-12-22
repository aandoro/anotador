import asyncio
from datetime import date, datetime, timezone
import io

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from app.core.security import get_current_user
from app.main import app
from app.models.personal_record import PersonalRecordModel
from app.models.routine import RoutineExerciseModel, RoutineSetModel, RoutineVersionModel
from app.repositories.routine_repository import RoutineVersionConflictError
from app.schemas.routine import (
    AthleteExerciseSetsUpdateRequest,
    AthleteRoutineSetsUpdateRequest,
    RoutineUpdateRequest,
)
from app.schemas.user import UserProfileResponse
from app.services.routine_service import (
    HEADERS,
    LEGACY_HEADERS,
    MAX_WORKBOOK_BYTES,
    RoutineService,
    get_routine_service,
)


def coach(role="coach"):
    return UserProfileResponse(
        id="coach-1",
        email="coach@example.com",
        first_name="Casey",
        last_name="Coach",
        role=role,
    )


def athlete(user_id="athlete-1", role="athlete"):
    return UserProfileResponse(
        id=user_id,
        email="athlete@example.com",
        first_name="Ari",
        last_name="Athlete",
        role=role,
    )


class RoutineRepositoryFake:
    def __init__(self):
        self.active = None
        self.activated = []
        self.conditional_versions = []
        self.raise_conflict = False
        self.exercises_by_version = {}

    def active_routine(self, athlete_id):
        return self.active

    def activate_version(self, athlete_id, created_by, exercises):
        self.activated.append((athlete_id, created_by, exercises))
        version_number = len(self.activated)
        version_id = f"version-{version_number}"
        self.exercises_by_version[version_id] = [
            {
                **ex,
                "id": f"new-ex-{version_number}-{idx}",
            }
            for idx, ex in enumerate(exercises, start=1)
        ]
        return {"id": version_id, "version_number": version_number}

    def list_exercises_for_version(self, version_id):
        return self.exercises_by_version.get(version_id, [])

    def activate_version_if_current(
        self, athlete_id, created_by, expected_version_id, exercises
    ):
        self.conditional_versions.append(expected_version_id)
        if self.raise_conflict:
            raise RoutineVersionConflictError
        return self.activate_version(athlete_id, created_by, exercises)


class TrainerRepositoryFake:
    def has_coach_relationship(self, coach_id, athlete_id):
        return coach_id == "coach-1" and athlete_id == "athlete-1"

    def get_profile(self, athlete_id):
        return {"first_name": "Ari", "last_name": "Athlete"} if athlete_id == "athlete-1" else None


class ExerciseRepositoryFake:
    def list_catalog(self):
        return [type("Exercise", (), {"id": "ex-001", "name": "Sentadilla Trasera"})()]


class PersonalRecordRepositoryFake:
    def __init__(self):
        self.records = []
        self.calls = []

    def replace_by_routine_lineage(self, user_id, lineage_id, records):
        self.calls.append((user_id, lineage_id, records))
        self.records = [
            row
            for row in self.records
            if not (
                row.get("user_id") == user_id
                and row.get("routine_exercise_lineage_id") == lineage_id
            )
        ]
        created = []
        for idx, rec in enumerate(records, start=1):
            row = {"id": f"pr-{len(self.records) + idx}", **rec}
            self.records.append(row)
            created.append(PersonalRecordModel(**row))
        return created


def make_service():
    routine_repo = RoutineRepositoryFake()
    record_repo = PersonalRecordRepositoryFake()
    service = RoutineService(
        routine_repository=routine_repo,
        trainer_repository=TrainerRepositoryFake(),
        exercise_repository=ExerciseRepositoryFake(),
        personal_record_repository=record_repo,
    )
    return service, routine_repo


def make_service_with_records():
    service, routine_repo = make_service()
    return service, routine_repo, service.records


def workbook_bytes(rows, title="CualquierNombre"):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title
    for row in rows:
        sheet.append(row)
    return workbook


def upload(workbook):
    output = io.BytesIO()
    workbook.save(output)
    return UploadFile(filename="rutina.xlsx", file=io.BytesIO(output.getvalue()))


def test_export_has_required_tabs_columns_real_catalog_and_template():
    service, _ = make_service()
    data, filename = asyncio.run(service.export(coach(), "athlete-1"))
    workbook = load_workbook(io.BytesIO(data))
    assert workbook.worksheets[0].title == "Rutina"
    assert list(workbook.worksheets[0].values)[0] == tuple(HEADERS)
    assert workbook.worksheets[1].title == "Catalogo_Ejercicios"
    assert list(workbook.worksheets[1].values)[1] == ("Sentadilla Trasera",)
    assert workbook.worksheets[0].data_validations.count == 1
    validation = workbook.worksheets[0].data_validations.dataValidation[0]
    assert "Catalogo_Ejercicios" in validation.formula1
    assert filename.startswith("rutina_ari-athlete_") and filename.endswith(".xlsx")


def test_export_writes_week_and_individual_set_details():
    service, repository = make_service()
    repository.active = {
        "exercises": [
            {
                "week_number": 2,
                "day_number": 1,
                "day": "LUNES - PUSH",
                "warmup_notes": "Movilidad",
                "sort_order": 1,
                "exercise_name": "Sentadilla Trasera",
                "rest_seconds": 120,
                "notes": None,
                "sets": 2,
                "weight_kg": 75,
                "repetitions": 8,
                "rir_rpe": 7,
                "set_details": [
                    {
                        "set_number": 1,
                        "weight_kg": 75,
                        "repetitions": 8,
                        "rir_rpe": 7,
                    },
                    {
                        "set_number": 2,
                        "weight_kg": 77.5,
                        "repetitions": 8,
                        "rir_rpe": 8,
                    },
                ],
            }
        ]
    }

    data, _ = asyncio.run(service.export(coach(), "athlete-1"))
    sheet = load_workbook(io.BytesIO(data)).worksheets[0]
    headers, row = list(sheet.values)[:2]

    assert headers == tuple(HEADERS)
    assert row[:8] == (2, 1, "LUNES - PUSH", "Movilidad", 1, "Sentadilla Trasera", 2, None)
    assert row[8:14] == (75, 8, 7, 77.5, 8, 8)


def test_import_reads_first_sheet_and_switches_only_after_full_validation():
    service, repository = make_service()
    workbook = workbook_bytes([
        LEGACY_HEADERS,
        ["Día A", 1, "Sentadilla Trasera", 3, 5, 80, 8, 120, "Técnica"],
        [None] * len(LEGACY_HEADERS),
    ])
    result = asyncio.run(service.import_file(coach(), "athlete-1", upload(workbook)))
    assert result.imported_rows == 1
    assert repository.activated[0][0:2] == ("athlete-1", "coach-1")
    assert repository.activated[0][2][0]["exercise_name"] == "Sentadilla Trasera"
    assert len(repository.activated[0][2][0]["set_details"]) == 3

    invalid = workbook_bytes([
        LEGACY_HEADERS,
        ["", 0, "No existe", 0, 3, -1, "bad", -2, 42],
    ])
    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.import_file(coach(), "athlete-1", upload(invalid)))
    assert exc.value.status_code == 422
    assert len(exc.value.detail) >= 8
    assert len(repository.activated) == 1


def test_import_preserves_week_day_and_each_set_values():
    service, repository = make_service()
    first_row = [
        1, 1, "LUNES - PUSH", "Movilidad y aproximación", 1,
        "Press banca con barra", 2, "Controlar técnica",
        75, 8, 7, 77.5, 8, 8,
    ]
    first_row += [None] * (len(HEADERS) - len(first_row))
    repeated_row = [
        1, 1, "LUNES - PUSH", None, 2,
        "Press banca con barra", 2, None,
        70, 10, 7,
    ]
    repeated_row += [None] * (len(HEADERS) - len(repeated_row))
    second_row = [
        2, 1, "LUNES - PUSH", None, 1,
        "Press banca con barra", 2, None,
        80, 6, 8,
    ]
    second_row += [None] * (len(HEADERS) - len(second_row))
    workbook = workbook_bytes([HEADERS, first_row, repeated_row, second_row])

    result = asyncio.run(service.import_file(coach(), "athlete-1", upload(workbook)))

    assert result.imported_rows == 3
    first, repeated, second = repository.activated[0][2]
    assert (first["week_number"], first["day_number"], first["day"]) == (
        1, 1, "LUNES - PUSH"
    )
    assert first["exercise_name"] == "Press banca con barra"
    assert first["warmup_notes"] == "Movilidad y aproximación"
    assert repeated["warmup_notes"] == "Movilidad y aproximación"
    assert first["rest_seconds"] == 120
    assert first["set_details"] == [
        {"set_number": 1, "weight_kg": 75.0, "repetitions": 8, "rir_rpe": 7.0},
        {"set_number": 2, "weight_kg": 77.5, "repetitions": 8, "rir_rpe": 8.0},
    ]
    assert second["week_number"] == 2
    assert second["set_details"] == [
        {"set_number": 1, "weight_kg": 80.0, "repetitions": 6, "rir_rpe": 8.0},
    ]


def test_import_reads_visual_week_day_and_series_blocks():
    service, repository = make_service()
    workbook = Workbook()
    sheet = workbook.active
    sheet["D4"] = "SEMANA 1"
    sheet["D7"] = "Día 1"
    sheet["B8"] = "Entrada en calor: movilidad"
    sheet["B9"] = "Descanso entre series"
    sheet["C9"] = "Orden ejercicios"
    sheet["D9"] = "LUNES - PUSH"
    sheet.merge_cells("E9:G9")
    sheet["E9"] = "Serie 1"
    sheet.merge_cells("I9:K9")
    sheet["I9"] = "Serie 2"
    for column, label in (("E", "KG"), ("F", "Repeticiones"), ("G", "RPE"),
                          ("I", "KG"), ("J", "Repeticiones"), ("K", "RPE")):
        sheet[f"{column}10"] = label
    sheet["B11"] = "2’"
    sheet["C11"] = 1
    sheet["D11"] = "Press banca con barra"
    sheet["E11"], sheet["F11"], sheet["G11"] = 75, 8, 7
    sheet["I11"], sheet["J11"], sheet["K11"] = 77.5, 8, 8
    sheet["D14"] = "Día 2"
    sheet["B16"] = "Descanso entre series"
    sheet["C16"] = "Orden ejercicios"
    sheet["D16"] = "MARTES - PULL"
    sheet.merge_cells("E16:G16")
    sheet["E16"] = "Serie 1"
    for column, label in (("E", "KG"), ("F", "Repeticiones"), ("G", "RPE")):
        sheet[f"{column}17"] = label
    sheet["B18"] = 3
    sheet["C18"] = 1
    sheet["D18"] = "Remo con barra"
    sheet["E18"], sheet["F18"], sheet["G18"] = 60, 10, 8

    result = asyncio.run(
        service.import_file(coach(), "athlete-1", upload(workbook))
    )

    assert result.imported_rows == 2
    first, second = repository.activated[0][2]
    assert (first["week_number"], first["day_number"], first["day"]) == (
        1, 1, "LUNES - PUSH"
    )
    assert first["warmup_notes"] == "movilidad"
    assert first["rest_seconds"] == 120
    assert len(first["set_details"]) == 2
    assert (second["day_number"], second["day"]) == (2, "MARTES - PULL")
    assert second["rest_seconds"] == 180


def test_import_rejects_a_gap_between_series_without_activating():
    service, repository = make_service()
    row = [
        1, 1, "MARTES - PULL", None, 1, "Sentadilla Trasera", 90, None,
        75, 8, 7, None, None, None, 80, 6, 8,
    ]
    row += [None] * (len(HEADERS) - len(row))
    workbook = workbook_bytes([HEADERS, row])

    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.import_file(coach(), "athlete-1", upload(workbook)))

    assert exc.value.status_code == 422
    assert any("serie vacía" in issue["message"] for issue in exc.value.detail)
    assert repository.activated == []


def test_import_rejects_conflicting_session_names_for_same_day():
    service, repository = make_service()
    first = [
        1, 1, "LUNES - PUSH", None, 1, "Sentadilla Trasera", 2, None,
        75, 8, 7,
    ]
    second = [
        1, 1, "MARTES - PULL", None, 2, "Sentadilla Trasera", 2, None,
        75, 8, 7,
    ]
    rows = [
        row + [None] * (len(HEADERS) - len(row))
        for row in (first, second)
    ]

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            service.import_file(
                coach(), "athlete-1", upload(workbook_bytes([HEADERS, *rows]))
            )
        )

    assert exc.value.status_code == 422
    assert any("nombre de sesión" in issue["message"] for issue in exc.value.detail)
    assert repository.activated == []


def test_coach_edits_active_routine_as_a_new_version():
    service, repository = make_service()
    version_id = "00000000-0000-0000-0000-000000000004"
    repository.active = {"id": version_id}
    payload = RoutineUpdateRequest(
        expected_version_id=version_id,
        exercises=[
            {
                "week_number": 2,
                "day_number": 1,
                "day": "LUNES - PUSH",
                "warmup_notes": "Movilidad",
                "sort_order": 1,
                "exercise_name": "Press banca con barra",
                "rest_seconds": 120,
                "notes": "Pausa abajo",
                "set_details": [
                    {
                        "set_number": 1,
                        "weight_kg": 75,
                        "repetitions": 8,
                        "rir_rpe": 7,
                    },
                    {
                        "set_number": 2,
                        "weight_kg": 77.5,
                        "repetitions": 8,
                        "rir_rpe": 8,
                    },
                ],
            }
        ],
    )

    result = asyncio.run(
        service.update_active(coach(), "athlete-1", payload)
    )

    assert result.version_number == 1
    assert result.updated_rows == 1
    assert repository.activated[0][0:2] == ("athlete-1", "coach-1")
    assert repository.conditional_versions == [version_id]
    exercise = repository.activated[0][2][0]
    assert exercise["week_number"] == 2
    assert exercise["set_details"][1]["weight_kg"] == 77.5
    assert exercise["warmup_notes"] == "Movilidad"


def test_coach_edit_rejects_stale_version_and_allows_superseries_order():
    service, repository = make_service()
    active_version_id = "00000000-0000-0000-0000-000000000005"
    payload = RoutineUpdateRequest(
        expected_version_id="00000000-0000-0000-0000-000000000004",
        exercises=[
            {
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES - PUSH",
                "sort_order": 1,
                "exercise_name": "Press banca con barra",
                "set_details": [
                    {
                        "set_number": 1,
                        "weight_kg": 75,
                        "repetitions": 8,
                    },
                ],
            }
        ],
    )
    repository.active = {"id": active_version_id}
    with pytest.raises(HTTPException) as stale:
        asyncio.run(service.update_active(coach(), "athlete-1", payload))
    assert stale.value.status_code == 409
    assert repository.activated == []

    payload.expected_version_id = active_version_id
    payload.exercises.append(
        payload.exercises[0].model_copy(
            update={"sort_order": 1, "exercise_name": "Aperturas con mancuernas"}
        )
    )
    result = asyncio.run(service.update_active(coach(), "athlete-1", payload))
    assert result.updated_rows == 2
    assert len(repository.activated) == 1
    saved = repository.activated[0][2]
    assert [item["sort_order"] for item in saved] == [1, 1]
    assert [item["exercise_name"] for item in saved] == [
        "Press banca con barra",
        "Aperturas con mancuernas",
    ]


def test_coach_edit_maps_atomic_version_conflict_to_http_409():
    service, repository = make_service()
    version_id = "00000000-0000-0000-0000-000000000005"
    repository.active = {"id": version_id}
    repository.raise_conflict = True
    payload = RoutineUpdateRequest(
        expected_version_id=version_id,
        exercises=[
            {
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES - PUSH",
                "sort_order": 1,
                "exercise_name": "Press banca con barra",
                "set_details": [
                    {
                        "set_number": 1,
                        "weight_kg": 75,
                        "repetitions": 8,
                    },
                ],
            }
        ],
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.update_active(coach(), "athlete-1", payload))

    assert exc.value.status_code == 409
    assert repository.activated == []


def test_export_and_import_require_exact_linked_athlete():
    service, repository = make_service()
    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.export(coach(), "athlete-2"))
    assert exc.value.status_code == 404
    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.export(coach("athlete"), "athlete-1"))
    assert exc.value.status_code == 403
    assert repository.activated == []


def test_import_rejects_workbooks_over_five_megabytes():
    service, repository = make_service()
    large_upload = UploadFile(
        filename="rutina.xlsx",
        file=io.BytesIO(b"x" * (MAX_WORKBOOK_BYTES + 1)),
    )
    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.import_file(coach(), "athlete-1", large_upload))
    assert exc.value.status_code == 413
    assert repository.activated == []


def test_athlete_edits_active_routine_sets_preserving_metadata_and_other_exercises():
    service, repository = make_service()
    version_id = "00000000-0000-0000-0000-000000000010"
    ex_1_id = "00000000-0000-0000-0000-000000000101"
    ex_2_id = "00000000-0000-0000-0000-000000000102"
    lineage_1 = "11111111-1111-1111-1111-111111111101"
    lineage_2 = "11111111-1111-1111-1111-111111111102"
    repository.active = RoutineVersionModel(
        id=version_id,
        athlete_id="athlete-1",
        version_number=3,
        is_active=True,
        created_by="coach-1",
        exercises=[
            RoutineExerciseModel(
                id=ex_1_id,
                routine_version_id=version_id,
                week_number=2,
                day_number=1,
                day="LUNES - PUSH",
                sort_order=1,
                exercise_name="Press banca con barra",
                sets=2,
                repetitions=8,
                weight_kg=75.0,
                rir_rpe=7.0,
                rest_seconds=120,
                notes="Pausa de 1s",
                warmup_notes="Movilidad hombro",
                lineage_id=lineage_1,
                set_details=[
                    RoutineSetModel(
                        set_number=1, weight_kg=75.0, repetitions="8-10", rir_rpe=7.0
                    ),
                    RoutineSetModel(
                        set_number=2, weight_kg=77.5, repetitions="8-10", rir_rpe=8.0
                    ),
                ],
            ),
            RoutineExerciseModel(
                id=ex_2_id,
                routine_version_id=version_id,
                week_number=2,
                day_number=1,
                day="LUNES - PUSH",
                sort_order=2,
                exercise_name="Sentadilla trasera",
                sets=3,
                repetitions=5,
                weight_kg=100.0,
                rir_rpe=8.5,
                rest_seconds=180,
                notes="Cinturón",
                warmup_notes="Movilidad hombro",
                lineage_id=lineage_2,
                set_details=[],
            ),
        ],
    )
    payload = AthleteRoutineSetsUpdateRequest(
        expected_version_id=version_id,
        exercises=[
            {
                "exercise_id": ex_1_id,
                "set_details": [
                    {"set_number": 1, "weight_kg": 80.0, "repetitions": 9, "rir_rpe": 7.5},
                    {"set_number": 2, "weight_kg": 82.5, "repetitions": 8, "rir_rpe": 8.5},
                ],
            }
        ],
    )

    result = asyncio.run(service.update_active_sets(athlete(), payload))

    assert result.version_number == 1
    assert result.updated_rows == 1
    assert result.recorded_prs == 0
    assert repository.conditional_versions == [version_id]
    assert len(repository.activated) == 1
    activated_athlete, created_by, saved_exercises = repository.activated[0]
    assert activated_athlete == "athlete-1"
    assert created_by == "athlete-1"
    assert len(saved_exercises) == 2

    first, second = saved_exercises
    assert first["week_number"] == 2
    assert first["day_number"] == 1
    assert first["day"] == "LUNES - PUSH"
    assert first["sort_order"] == 1
    assert first["exercise_name"] == "Press banca con barra"
    assert first["rest_seconds"] == 120
    assert first["warmup_notes"] == "Movilidad hombro"
    assert first["notes"] == "Pausa de 1s"
    assert first["lineage_id"] == lineage_1
    assert first["completed_at"] is None
    assert first["sets"] == 2
    assert first["weight_kg"] == 80.0
    assert first["repetitions"] == 9
    assert first["rir_rpe"] == 7.5
    assert first["set_details"] == [
        {
            "set_number": 1,
            "weight_kg": 80.0,
            "repetitions": 9,
            "rir_rpe": 7.5,
            "target_weight_kg": 75.0,
            "target_repetitions": "8-10",
            "target_rir_rpe": 7.0,
        },
        {
            "set_number": 2,
            "weight_kg": 82.5,
            "repetitions": 8,
            "rir_rpe": 8.5,
            "target_weight_kg": 77.5,
            "target_repetitions": "8-10",
            "target_rir_rpe": 8.0,
        },
    ]

    assert second["exercise_name"] == "Sentadilla trasera"
    assert second["lineage_id"] == lineage_2
    assert second["sets"] == 3
    assert second["weight_kg"] == 100.0
    assert second["repetitions"] == 5
    assert second["rir_rpe"] == 8.5
    assert second["rest_seconds"] == 180
    assert second["warmup_notes"] == "Movilidad hombro"
    assert second["notes"] == "Cinturón"
    assert second["set_details"] == [
        {"set_number": 1, "weight_kg": 100.0, "repetitions": 5, "rir_rpe": 8.5},
        {"set_number": 2, "weight_kg": 100.0, "repetitions": 5, "rir_rpe": 8.5},
        {"set_number": 3, "weight_kg": 100.0, "repetitions": 5, "rir_rpe": 8.5},
    ]


def test_athlete_set_edit_requires_athlete_role_and_active_routine():
    service, repository = make_service()
    payload = AthleteRoutineSetsUpdateRequest(
        expected_version_id="00000000-0000-0000-0000-000000000010",
        exercises=[
            {
                "exercise_id": "00000000-0000-0000-0000-000000000101",
                "set_details": [
                    {"set_number": 1, "weight_kg": 70.0, "repetitions": 8, "rir_rpe": 8},
                ],
            }
        ],
    )

    for forbidden_role in ("coach", "admin"):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(service.update_active_sets(coach(role=forbidden_role), payload))
        assert exc.value.status_code == 403

    with pytest.raises(HTTPException) as missing:
        asyncio.run(service.update_active_sets(athlete(), payload))
    assert missing.value.status_code == 404

    repository.active = {"id": "00000000-0000-0000-0000-000000000010", "exercises": []}
    with pytest.raises(HTTPException) as empty_ex:
        asyncio.run(service.update_active_sets(athlete(), payload))
    assert empty_ex.value.status_code == 404
    assert repository.activated == []


def test_athlete_set_edit_rejects_stale_and_atomic_version_conflict():
    service, repository = make_service()
    active_id = "00000000-0000-0000-0000-000000000011"
    ex_id = "00000000-0000-0000-0000-000000000101"
    repository.active = {
        "id": active_id,
        "exercises": [
            {
                "id": ex_id,
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES",
                "sort_order": 1,
                "exercise_name": "Press banca",
                "sets": 1,
                "repetitions": 8,
                "weight_kg": 60.0,
                "set_details": [
                    {"set_number": 1, "weight_kg": 60.0, "repetitions": 8},
                ],
            }
        ],
    }

    stale_payload = AthleteRoutineSetsUpdateRequest(
        expected_version_id="00000000-0000-0000-0000-000000000010",
        exercises=[
            {
                "exercise_id": ex_id,
                "set_details": [
                    {"set_number": 1, "weight_kg": 65.0, "repetitions": 8, "rir_rpe": 8},
                ],
            }
        ],
    )
    with pytest.raises(HTTPException) as stale:
        asyncio.run(service.update_active_sets(athlete(), stale_payload))
    assert stale.value.status_code == 409
    assert repository.activated == []

    repository.raise_conflict = True
    current_payload = AthleteRoutineSetsUpdateRequest(
        expected_version_id=active_id,
        exercises=stale_payload.exercises,
    )
    with pytest.raises(HTTPException) as atomic:
        asyncio.run(service.update_active_sets(athlete(), current_payload))
    assert atomic.value.status_code == 409
    assert repository.conditional_versions == [active_id]
    assert repository.activated == []


def test_athlete_set_edit_rejects_unknown_or_duplicate_exercise_ids():
    service, repository = make_service()
    active_id = "00000000-0000-0000-0000-000000000012"
    ex_id = "00000000-0000-0000-0000-000000000101"
    other_ex_id = "00000000-0000-0000-0000-000000000999"
    repository.active = {
        "id": active_id,
        "exercises": [
            {
                "id": ex_id,
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES",
                "sort_order": 1,
                "exercise_name": "Press banca",
                "sets": 1,
                "repetitions": 8,
                "weight_kg": 60.0,
                "set_details": [
                    {"set_number": 1, "weight_kg": 60.0, "repetitions": 8},
                ],
            }
        ],
    }

    foreign_payload = AthleteRoutineSetsUpdateRequest(
        expected_version_id=active_id,
        exercises=[
            {
                "exercise_id": other_ex_id,
                "set_details": [
                    {"set_number": 1, "weight_kg": 65.0, "repetitions": 8, "rir_rpe": 8},
                ],
            }
        ],
    )
    with pytest.raises(HTTPException) as foreign_exc:
        asyncio.run(service.update_active_sets(athlete(), foreign_payload))
    assert foreign_exc.value.status_code == 422

    duplicate_payload = AthleteRoutineSetsUpdateRequest(
        expected_version_id=active_id,
        exercises=[
            {
                "exercise_id": ex_id,
                "set_details": [
                    {"set_number": 1, "weight_kg": 65.0, "repetitions": 8, "rir_rpe": 8},
                ],
            },
            {
                "exercise_id": ex_id,
                "set_details": [
                    {"set_number": 1, "weight_kg": 70.0, "repetitions": 8, "rir_rpe": 9},
                ],
            },
        ],
    )
    with pytest.raises(HTTPException) as dup_exc:
        asyncio.run(service.update_active_sets(athlete(), duplicate_payload))
    assert dup_exc.value.status_code == 422
    assert repository.activated == []


def test_athlete_sets_schema_forbids_extra_fields_and_non_consecutive_sets():
    valid_uuid = "00000000-0000-0000-0000-000000000101"
    for extra_field in ("exercise_name", "notes", "day", "rest_seconds", "warmup_notes"):
        with pytest.raises(ValidationError):
            AthleteExerciseSetsUpdateRequest(
                exercise_id=valid_uuid,
                set_details=[{"set_number": 1, "weight_kg": 50.0, "repetitions": 10, "rir_rpe": 8}],
                **{extra_field: "forbidden"},
            )

    with pytest.raises(ValidationError):
        AthleteRoutineSetsUpdateRequest(
            expected_version_id=valid_uuid,
            exercises=[
                {
                    "exercise_id": valid_uuid,
                    "set_details": [{"set_number": 1, "weight_kg": 50.0, "repetitions": 10, "rir_rpe": 8}],
                }
            ],
            unexpected_root="forbidden",
        )

    with pytest.raises(ValidationError) as seq_exc:
        AthleteExerciseSetsUpdateRequest(
            exercise_id=valid_uuid,
            set_details=[
                {"set_number": 1, "weight_kg": 50.0, "repetitions": 10, "rir_rpe": 8},
                {"set_number": 3, "weight_kg": 55.0, "repetitions": 8, "rir_rpe": 9},
            ],
        )
    assert "Las series deben estar numeradas de forma consecutiva." in str(seq_exc.value)


def test_athlete_sets_endpoint_delegates_and_returns_save_response():
    service, repository = make_service()
    version_id = "00000000-0000-0000-0000-000000000020"
    ex_id = "00000000-0000-0000-0000-000000000201"
    repository.active = {
        "id": version_id,
        "exercises": [
            {
                "id": ex_id,
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES",
                "sort_order": 1,
                "exercise_name": "Press banca",
                "sets": 1,
                "repetitions": 8,
                "weight_kg": 60.0,
                "set_details": [
                    {"set_number": 1, "weight_kg": 60.0, "repetitions": 8},
                ],
            }
        ],
    }

    app.dependency_overrides[get_current_user] = lambda: athlete()
    app.dependency_overrides[get_routine_service] = lambda: service
    try:
        client = TestClient(app)
        response = client.put(
            "/api/v1/trainers/routine/active/sets",
            json={
                "expected_version_id": version_id,
                "exercises": [
                    {
                        "exercise_id": ex_id,
                        "set_details": [
                            {"set_number": 1, "weight_kg": 65.0, "repetitions": 8, "rir_rpe": 8},
                        ],
                    }
                ],
            },
        )
        assert response.status_code == 200
        assert response.json() == {"version_number": 1, "updated_rows": 1, "recorded_prs": 0}

        bad_extra = client.put(
            "/api/v1/trainers/routine/active/sets",
            json={
                "expected_version_id": version_id,
                "exercises": [
                    {
                        "exercise_id": ex_id,
                        "exercise_name": "Hack",
                        "set_details": [
                            {"set_number": 1, "weight_kg": 65.0, "repetitions": 8, "rir_rpe": 8},
                        ],
                    }
                ],
            },
        )
        assert bad_extra.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_coach_ranges_optional_kg_rpe_and_xlsx_roundtrip_and_date_rejection():
    service, repository = make_service()
    version_id = "00000000-0000-0000-0000-000000000030"
    repository.active = {"id": version_id, "exercises": []}

    payload = RoutineUpdateRequest(
        expected_version_id=version_id,
        exercises=[
            {
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES - PUSH",
                "sort_order": 1,
                "exercise_name": "Press banca con barra",
                "set_details": [
                    {"set_number": 1, "weight_kg": None, "repetitions": "8-10", "rir_rpe": None},
                    {"set_number": 2, "weight_kg": 75.0, "repetitions": "8-8", "rir_rpe": 8.5},
                ],
            }
        ],
    )
    save_res = asyncio.run(service.update_active(coach(), "athlete-1", payload))
    assert save_res.updated_rows == 1
    saved_ex = repository.activated[0][2][0]
    assert saved_ex["repetitions"] == 8
    assert saved_ex["weight_kg"] is None
    assert saved_ex["rir_rpe"] is None
    assert saved_ex["set_details"][0]["repetitions"] == "8-10"
    assert saved_ex["set_details"][1]["repetitions"] == 8

    # Export with None KG and rep ranges formats Serie N - Repeticiones as '@' text
    repository.active = {"id": version_id, "exercises": [saved_ex]}
    exported_bytes, _ = asyncio.run(service.export(coach(), "athlete-1"))
    wb = load_workbook(io.BytesIO(exported_bytes))
    sheet = wb.worksheets[0]
    assert sheet.cell(row=2, column=10).number_format == "@"
    assert sheet.cell(row=2, column=13).number_format == "@"
    assert sheet.cell(row=2, column=9).value is None
    assert sheet.cell(row=2, column=10).value == "8-10"
    assert sheet.cell(row=2, column=11).value is None

    # Re-import exported workbook
    import_res = asyncio.run(service.import_file(coach(), "athlete-1", upload(wb)))
    assert import_res.imported_rows == 1
    imported_ex = repository.activated[1][2][0]
    assert imported_ex["weight_kg"] is None
    assert imported_ex["repetitions"] == 8
    assert imported_ex["set_details"][0]["repetitions"] == "8-10"

    # Excel date object in repetitions is rejected with 422 and clear message
    date_row = [
        1, 1, "LUNES - PUSH", None, 1, "Press banca con barra", 2, None,
        None, datetime(2026, 8, 10), None,
    ]
    date_row += [None] * (len(HEADERS) - len(date_row))
    with pytest.raises(HTTPException) as date_exc:
        asyncio.run(
            service.import_file(coach(), "athlete-1", upload(workbook_bytes([HEADERS, date_row])))
        )
    assert date_exc.value.status_code == 422
    assert any("Texto" in issue["message"] for issue in date_exc.value.detail)

    # Inverted range and out-of-bounds RPE are rejected
    with pytest.raises(ValidationError):
        RoutineUpdateRequest(
            expected_version_id=version_id,
            exercises=[
                {
                    "week_number": 1,
                    "day_number": 1,
                    "day": "LUNES",
                    "sort_order": 1,
                    "exercise_name": "Press",
                    "set_details": [{"set_number": 1, "repetitions": "12-8"}],
                }
            ],
        )
    for bad_rpe in (0, 10.5):
        with pytest.raises(ValidationError):
            RoutineUpdateRequest(
                expected_version_id=version_id,
                exercises=[
                    {
                        "week_number": 1,
                        "day_number": 1,
                        "day": "LUNES",
                        "sort_order": 1,
                        "exercise_name": "Press",
                        "set_details": [{"set_number": 1, "repetitions": 8, "rir_rpe": bad_rpe}],
                    }
                ],
            )


def test_superseries_allowed_in_xlsx_import():
    service, repository = make_service()
    row_a = [1, 1, "LUNES - PUSH", None, 1, "Press banca", 2, "Superserie A1", None, "8-10", None]
    row_b = [1, 1, "LUNES - PUSH", None, 1, "Remo con barra", 2, "Superserie A2", 60, "10-12", 8]
    rows = [row + [None] * (len(HEADERS) - len(row)) for row in (row_a, row_b)]
    result = asyncio.run(
        service.import_file(coach(), "athlete-1", upload(workbook_bytes([HEADERS, *rows])))
    )
    assert result.imported_rows == 2
    saved = repository.activated[0][2]
    assert [ex["sort_order"] for ex in saved] == [1, 1]
    assert [ex["exercise_name"] for ex in saved] == ["Press banca", "Remo con barra"]


def test_athlete_rejects_set_count_change_ranges_missing_kg_or_invalid_rpe():
    service, repository = make_service()
    version_id = "00000000-0000-0000-0000-000000000040"
    ex_id = "00000000-0000-0000-0000-000000000401"
    repository.active = {
        "id": version_id,
        "exercises": [
            {
                "id": ex_id,
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES",
                "sort_order": 1,
                "exercise_name": "Press banca",
                "sets": 2,
                "repetitions": 8,
                "weight_kg": None,
                "set_details": [
                    {"set_number": 1, "weight_kg": None, "repetitions": "8-10", "rir_rpe": None},
                    {"set_number": 2, "weight_kg": None, "repetitions": "8-10", "rir_rpe": None},
                ],
            }
        ],
    }

    # Changing set count (2 -> 1 or 2 -> 3) is rejected with 422
    for bad_sets in (
        [{"set_number": 1, "weight_kg": 70, "repetitions": 8, "rir_rpe": 8}],
        [
            {"set_number": 1, "weight_kg": 70, "repetitions": 8, "rir_rpe": 8},
            {"set_number": 2, "weight_kg": 70, "repetitions": 8, "rir_rpe": 8},
            {"set_number": 3, "weight_kg": 70, "repetitions": 8, "rir_rpe": 8},
        ],
    ):
        payload = AthleteRoutineSetsUpdateRequest(
            expected_version_id=version_id,
            exercises=[{"exercise_id": ex_id, "set_details": bad_sets}],
        )
        with pytest.raises(HTTPException) as exc:
            asyncio.run(service.update_active_sets(athlete(), payload))
        assert exc.value.status_code == 422

    # Range, missing KG, missing RPE, RPE 0 or 11 rejected by schema
    for invalid_set in (
        {"set_number": 1, "weight_kg": 70, "repetitions": "8-10", "rir_rpe": 8},
        {"set_number": 1, "weight_kg": None, "repetitions": 8, "rir_rpe": 8},
        {"set_number": 1, "weight_kg": 70, "repetitions": 8},
        {"set_number": 1, "weight_kg": 70, "repetitions": 8, "rir_rpe": 0},
        {"set_number": 1, "weight_kg": 70, "repetitions": 8, "rir_rpe": 10.5},
    ):
        with pytest.raises(ValidationError):
            AthleteExerciseSetsUpdateRequest(exercise_id=ex_id, set_details=[invalid_set])

    # Empty exercise update (neither set_details nor completed) rejected
    with pytest.raises(ValidationError):
        AthleteExerciseSetsUpdateRequest(exercise_id=ex_id)


def test_athlete_pending_edit_creates_no_prs_and_one_tap_complete_creates_prs_by_reps():
    service, repository, record_repo = make_service_with_records()
    version_id = "00000000-0000-0000-0000-000000000050"
    ex_id = "00000000-0000-0000-0000-000000000501"
    lineage_id = "22222222-2222-2222-2222-222222222501"
    repository.active = {
        "id": version_id,
        "exercises": [
            {
                "id": ex_id,
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES - PUSH",
                "sort_order": 1,
                "exercise_name": "Sentadilla Trasera",
                "sets": 4,
                "repetitions": 5,
                "weight_kg": 100.0,
                "rir_rpe": 8.0,
                "lineage_id": lineage_id,
                "completed_at": None,
                "set_details": [
                    {"set_number": 1, "weight_kg": 0.0, "repetitions": 10, "rir_rpe": 6.0},
                    {"set_number": 2, "weight_kg": 100.0, "repetitions": 5, "rir_rpe": 7.5},
                    {"set_number": 3, "weight_kg": 105.0, "repetitions": 5, "rir_rpe": 8.5},
                    {"set_number": 4, "weight_kg": 115.0, "repetitions": 3, "rir_rpe": 9.0},
                ],
            }
        ],
    }

    # Pending edit (completed omitted on pending exercise) creates no PRs
    pending_payload = AthleteRoutineSetsUpdateRequest(
        expected_version_id=version_id,
        exercises=[
            {
                "exercise_id": ex_id,
                "set_details": [
                    {"set_number": 1, "weight_kg": 0.0, "repetitions": 10, "rir_rpe": 6.0},
                    {"set_number": 2, "weight_kg": 100.0, "repetitions": 5, "rir_rpe": 7.5},
                    {"set_number": 3, "weight_kg": 105.0, "repetitions": 5, "rir_rpe": 8.5},
                    {"set_number": 4, "weight_kg": 115.0, "repetitions": 3, "rir_rpe": 9.0},
                ],
            }
        ],
    )
    pending_res = asyncio.run(service.update_active_sets(athlete(), pending_payload))
    assert pending_res.recorded_prs == 0
    assert record_repo.records == []

    # 1-tap complete groups by distinct reps and ignores 0 kg sets
    complete_payload = AthleteRoutineSetsUpdateRequest(
        expected_version_id=version_id,
        exercises=[{"exercise_id": ex_id, "completed": True}],
    )
    complete_res = asyncio.run(service.update_active_sets(athlete(), complete_payload))
    assert complete_res.recorded_prs == 2
    assert len(record_repo.records) == 2
    by_reps = {r["reps"]: r for r in record_repo.records}
    assert set(by_reps.keys()) == {3, 5}
    assert by_reps[5]["weight_kg"] == 105.0
    assert by_reps[5]["exercise_id"] == "ex-001"
    assert by_reps[5]["routine_exercise_lineage_id"] == lineage_id
    assert by_reps[5]["routine_exercise_id"] == "new-ex-2-1"
    assert "Semana 1 · Día 1 (LUNES - PUSH) · RPE 8.5" in by_reps[5]["notes"]
    assert by_reps[3]["weight_kg"] == 115.0
    assert "RPE 9" in by_reps[3]["notes"]


def test_one_tap_complete_rejects_incomplete_prescriptions_with_422():
    service, repository, record_repo = make_service_with_records()
    version_id = "00000000-0000-0000-0000-000000000060"
    ex_range_id = "00000000-0000-0000-0000-000000000601"
    ex_no_kg_id = "00000000-0000-0000-0000-000000000602"
    ex_no_rpe_id = "00000000-0000-0000-0000-000000000603"
    repository.active = {
        "id": version_id,
        "exercises": [
            {
                "id": ex_range_id,
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES",
                "sort_order": 1,
                "exercise_name": "Press",
                "sets": 1,
                "repetitions": 8,
                "weight_kg": 60.0,
                "set_details": [{"set_number": 1, "weight_kg": 60.0, "repetitions": "8-10", "rir_rpe": 8.0}],
            },
            {
                "id": ex_no_kg_id,
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES",
                "sort_order": 2,
                "exercise_name": "Remo",
                "sets": 1,
                "repetitions": 8,
                "weight_kg": None,
                "set_details": [{"set_number": 1, "weight_kg": None, "repetitions": 8, "rir_rpe": 8.0}],
            },
            {
                "id": ex_no_rpe_id,
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES",
                "sort_order": 3,
                "exercise_name": "Curl",
                "sets": 1,
                "repetitions": 10,
                "weight_kg": 20.0,
                "set_details": [{"set_number": 1, "weight_kg": 20.0, "repetitions": 10, "rir_rpe": None}],
            },
        ],
    }

    for bad_id in (ex_range_id, ex_no_kg_id, ex_no_rpe_id):
        payload = AthleteRoutineSetsUpdateRequest(
            expected_version_id=version_id,
            exercises=[{"exercise_id": bad_id, "completed": True}],
        )
        with pytest.raises(HTTPException) as exc:
            asyncio.run(service.update_active_sets(athlete(), payload))
        assert exc.value.status_code == 422
    assert repository.activated == []
    assert record_repo.records == []


def test_completed_reedit_avoids_duplicate_prs_preserves_targets_and_unmark_deletes_prs():
    service, repository, record_repo = make_service_with_records()
    version_1 = "00000000-0000-0000-0000-000000000070"
    version_2 = "00000000-0000-0000-0000-000000000071"
    ex_id = "00000000-0000-0000-0000-000000000701"
    lineage_id = "33333333-3333-3333-3333-333333333701"
    repository.active = {
        "id": version_1,
        "exercises": [
            {
                "id": ex_id,
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES",
                "sort_order": 1,
                "exercise_name": "Press Militar",
                "sets": 1,
                "repetitions": 6,
                "weight_kg": None,
                "lineage_id": lineage_id,
                "completed_at": None,
                "set_details": [
                    {"set_number": 1, "weight_kg": None, "repetitions": "6-8", "rir_rpe": None}
                ],
            }
        ],
    }

    # 1. Athlete fills and completes
    first_res = asyncio.run(
        service.update_active_sets(
            athlete(),
            AthleteRoutineSetsUpdateRequest(
                expected_version_id=version_1,
                exercises=[
                    {
                        "exercise_id": ex_id,
                        "completed": True,
                        "set_details": [
                            {"set_number": 1, "weight_kg": 50.0, "repetitions": 7, "rir_rpe": 8.0}
                        ],
                    }
                ],
            ),
        )
    )
    assert first_res.recorded_prs == 1
    assert len(record_repo.records) == 1
    assert record_repo.records[0]["weight_kg"] == 50.0

    # 2. Simulate active routine moving to v2 and athlete re-editing while completed
    v2_ex = {**repository.activated[0][2][0], "id": ex_id}
    repository.active = {"id": version_2, "exercises": [v2_ex]}
    second_res = asyncio.run(
        service.update_active_sets(
            athlete(),
            AthleteRoutineSetsUpdateRequest(
                expected_version_id=version_2,
                exercises=[
                    {
                        "exercise_id": ex_id,
                        "set_details": [
                            {"set_number": 1, "weight_kg": 55.0, "repetitions": 7, "rir_rpe": 9.0}
                        ],
                    }
                ],
            ),
        )
    )
    assert second_res.recorded_prs == 1
    assert len(record_repo.records) == 1
    assert record_repo.records[0]["weight_kg"] == 55.0
    saved_v2_set = repository.activated[1][2][0]["set_details"][0]
    assert saved_v2_set["target_weight_kg"] is None
    assert saved_v2_set["target_repetitions"] == "6-8"
    assert saved_v2_set["target_rir_rpe"] is None

    # 3. Unmark removes PRs
    v3_ex = {**repository.activated[1][2][0], "id": ex_id}
    repository.active = {"id": version_2, "exercises": [v3_ex]}
    unmark_res = asyncio.run(
        service.update_active_sets(
            athlete(),
            AthleteRoutineSetsUpdateRequest(
                expected_version_id=version_2,
                exercises=[{"exercise_id": ex_id, "completed": False}],
            ),
        )
    )
    assert unmark_res.recorded_prs == 0
    assert record_repo.records == []
    assert repository.activated[2][2][0]["completed_at"] is None


def test_coach_update_active_preserves_lineage_and_completed_at():
    service, repository = make_service()
    version_id = "00000000-0000-0000-0000-000000000080"
    ex_id = "00000000-0000-0000-0000-000000000801"
    lineage_id = "44444444-4444-4444-4444-444444444801"
    completed_dt = datetime(2026, 12, 4, 15, 30, tzinfo=timezone.utc)
    repository.active = {
        "id": version_id,
        "exercises": [
            {
                "id": ex_id,
                "lineage_id": lineage_id,
                "completed_at": completed_dt,
            }
        ],
    }

    payload = RoutineUpdateRequest(
        expected_version_id=version_id,
        exercises=[
            {
                "id": ex_id,
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES",
                "sort_order": 1,
                "exercise_name": "Press banca",
                "set_details": [{"set_number": 1, "weight_kg": 80, "repetitions": "8-10", "rir_rpe": 8}],
            },
            {
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES",
                "sort_order": 2,
                "exercise_name": "Fondos",
                "set_details": [{"set_number": 1, "repetitions": "10-12"}],
            },
        ],
    )
    res = asyncio.run(service.update_active(coach(), "athlete-1", payload))
    assert res.updated_rows == 2
    saved_existing, saved_new = repository.activated[0][2]
    assert saved_existing["lineage_id"] == lineage_id
    assert saved_existing["completed_at"] == completed_dt.isoformat()
    assert saved_new["lineage_id"] != lineage_id
    assert saved_new["completed_at"] is None


def test_routine_parsing_edge_cases_and_pr_repository_replace_by_lineage():
    from types import SimpleNamespace
    from app.repositories.personal_record_repository import PersonalRecordRepository
    from app.utils.routine_parsing import (
        format_pr_notes,
        parse_athlete_repetitions,
        parse_coach_repetitions,
        sanitize_pr_exercise_name,
    )

    assert parse_coach_repetitions(8) == (8, 8)
    assert parse_coach_repetitions(8.0) == (8, 8)
    assert parse_coach_repetitions(" 8 - 10 ") == ("8-10", 8)
    assert parse_coach_repetitions("8-8") == (8, 8)
    for bad_coach in (True, False, None, 8.5, 0, -2, "0-8", "10-8", "libre", date(2026, 8, 10), datetime(2026, 8, 10)):
        with pytest.raises(ValueError):
            parse_coach_repetitions(bad_coach)

    assert parse_athlete_repetitions(8) == 8
    assert parse_athlete_repetitions(8.0) == 8
    assert parse_athlete_repetitions(" 12 ") == 12
    for bad_athlete in (True, False, None, 8.5, 0, -1, "8-10", "abc", date(2026, 8, 10)):
        with pytest.raises(ValueError):
            parse_athlete_repetitions(bad_athlete)

    assert sanitize_pr_exercise_name(" A ") is None
    assert len(sanitize_pr_exercise_name("X" * 200)) == 150
    note = format_pr_notes({"week_number": 1, "day_number": 1, "day": "LUNES - PUSH"}, 8.5)
    assert note == "Rutina · Semana 1 · Día 1 (LUNES - PUSH) · RPE 8.5"

    # Test PersonalRecordRepository.replace_by_routine_lineage with FakeClient (delete + insert)
    class FakeQuery:
        def __init__(self, log):
            self._log = log
            self._op = None
            self._filters = []
            self._payload = None

        def delete(self):
            self._op = "delete"
            return self

        def insert(self, payload):
            self._op = "insert"
            self._payload = payload
            return self

        def eq(self, col, val):
            self._filters.append((col, val))
            return self

        def execute(self):
            self._log.append((self._op, list(self._filters), self._payload))
            if self._op == "insert":
                return SimpleNamespace(
                    data=[
                        {"id": f"pr-{idx}", **row}
                        for idx, row in enumerate(self._payload, start=1)
                    ]
                )
            return SimpleNamespace(data=[])

    class FakeClient:
        def __init__(self):
            self.calls = []

        def table(self, name):
            assert name == "personal_records"
            return FakeQuery(self.calls)

    fake_client = FakeClient()
    repo = PersonalRecordRepository(admin_client=fake_client)
    created = repo.replace_by_routine_lineage(
        "athlete-1",
        "lin-1",
        [
            {
                "user_id": "athlete-1",
                "exercise_name": "Sentadilla",
                "routine_exercise_lineage_id": "lin-1",
                "weight_kg": 100.0,
                "reps": 5,
                "record_date": date(2026, 12, 4),
            }
        ],
    )
    assert len(created) == 1
    assert created[0].id == "pr-1"
    assert len(fake_client.calls) == 2
    assert fake_client.calls[0] == (
        "delete",
        [("user_id", "athlete-1"), ("routine_exercise_lineage_id", "lin-1")],
        None,
    )
    assert fake_client.calls[1][0] == "insert"
    assert fake_client.calls[1][2][0]["record_date"] == "2026-12-04"

    cleared = repo.replace_by_routine_lineage("athlete-1", "lin-1", [])
    assert cleared == []
    assert len(fake_client.calls) == 3
    assert fake_client.calls[2][0] == "delete"

    # Test PersonalRecordRepository.replace_by_routine_lineage raises DB errors instead of silent fallback
    class FailingClient:
        def table(self, _name):
            raise RuntimeError("DB down")

    prod_repo = PersonalRecordRepository(admin_client=FailingClient())
    with pytest.raises(RuntimeError, match="DB down"):
        prod_repo.replace_by_routine_lineage("athlete-1", "lin-1", [])



