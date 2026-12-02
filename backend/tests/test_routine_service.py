import asyncio
import io

import pytest
from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from starlette.datastructures import UploadFile

from app.schemas.user import UserProfileResponse
from app.services.routine_service import HEADERS, MAX_WORKBOOK_BYTES, RoutineService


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

    def active_routine(self, athlete_id):
        return self.active

    def activate_version(self, athlete_id, created_by, exercises):
        self.activated.append((athlete_id, created_by, exercises))
        return {"version_number": len(self.activated)}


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


def test_import_reads_first_sheet_and_switches_only_after_full_validation():
    service, repository = make_service()
    workbook = workbook_bytes([
        HEADERS,
        ["Día A", 1, "Sentadilla Trasera", 3, 5, 80, 8, 120, "Técnica"],
        [None] * len(HEADERS),
    ])
    result = asyncio.run(service.import_file(coach(), "athlete-1", upload(workbook)))
    assert result.imported_rows == 1
    assert repository.activated[0][0:2] == ("athlete-1", "coach-1")
    assert repository.activated[0][2][0]["exercise_name"] == "Sentadilla Trasera"

    invalid = workbook_bytes([
        HEADERS,
        ["", 0, "No existe", 0, 3, -1, "bad", -2, 42],
    ])
    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.import_file(coach(), "athlete-1", upload(invalid)))
    assert exc.value.status_code == 422
    assert len(exc.value.detail) >= 8
    assert len(repository.activated) == 1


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
