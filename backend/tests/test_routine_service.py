import asyncio
import io

import pytest
from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from starlette.datastructures import UploadFile

from app.schemas.user import UserProfileResponse
from app.schemas.routine import RoutineUpdateRequest
from app.repositories.routine_repository import RoutineVersionConflictError
from app.services.routine_service import (
    HEADERS,
    LEGACY_HEADERS,
    MAX_WORKBOOK_BYTES,
    RoutineService,
)


def coach(role="coach"):
    return UserProfileResponse(
        id="coach-1",
        email="coach@example.com",
        first_name="Casey",
        last_name="Coach",
        role=role,
    )


class RoutineRepositoryFake:
    def __init__(self):
        self.active = None
        self.activated = []
        self.conditional_versions = []
        self.raise_conflict = False

    def active_routine(self, athlete_id):
        return self.active

    def activate_version(self, athlete_id, created_by, exercises):
        self.activated.append((athlete_id, created_by, exercises))
        return {"version_number": len(self.activated)}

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
        return [type("Exercise", (), {"name": "Sentadilla Trasera"})()]


def make_service():
    routine_repo = RoutineRepositoryFake()
    service = RoutineService(
        routine_repository=routine_repo,
        trainer_repository=TrainerRepositoryFake(),
        exercise_repository=ExerciseRepositoryFake(),
    )
    return service, routine_repo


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


def test_coach_edit_rejects_stale_version_and_invalid_order():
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
    payload.exercises.append(payload.exercises[0].model_copy(update={"sort_order": 1}))
    with pytest.raises(HTTPException) as duplicate_order:
        asyncio.run(service.update_active(coach(), "athlete-1", payload))
    assert duplicate_order.value.status_code == 422
    assert repository.activated == []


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
