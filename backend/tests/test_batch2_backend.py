import asyncio
import math
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import settings
from app.main import create_app
from app.schemas.auth import ResetPasswordRequest, UserLoginRequest, UserRegisterRequest
from app.schemas.personal_record import (
    PersonalRecordCreateRequest,
    PersonalRecordUpdateRequest,
)
from app.schemas.routine import AthleteExerciseSetsUpdateRequest, AthleteRoutineSetsUpdateRequest
from app.schemas.user import (
    UserPasswordUpdateRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
)
from app.services.routine_service import RoutineService
from app.utils import validate_strong_password


def _user(role="athlete", user_id="athlete-1"):
    return UserProfileResponse(
        id=user_id,
        email=f"{role}@example.com",
        first_name="Test",
        last_name="User",
        role=role,
    )


def test_routine_export_returns_404_before_building_workbook_when_athlete_missing():
    class FakeRoutineRepo:
        def active_routine(self, _athlete_id):
            return {"exercises": []}

    class FakeTrainerRepo:
        def has_coach_relationship(self, coach_id, athlete_id):
            return coach_id == "coach-1" and athlete_id == "athlete-1"

        def get_profile(self, _athlete_id):
            return None

    class FakeExerciseRepo:
        def list_catalog(self):
            return []

    service = RoutineService(
        routine_repository=FakeRoutineRepo(),
        trainer_repository=FakeTrainerRepo(),
        exercise_repository=FakeExerciseRepo(),
        personal_record_repository=object(),
    )
    called_build = []
    service._build_export_workbook = lambda *_args: called_build.append(True)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.export(_user(role="coach", user_id="coach-1"), "athlete-1"))

    assert exc.value.status_code == 404
    assert called_build == []


def test_routine_update_active_sets_skips_catalog_and_exercise_lookup_when_uncompleted():
    version_uuid = str(uuid4())
    exercise_uuid = str(uuid4())
    list_exercises_calls = []
    list_catalog_calls = []

    class TrackingRoutineRepo:
        def active_routine(self, _athlete_id):
            return {
                "id": version_uuid,
                "exercises": [
                    {
                        "id": exercise_uuid,
                        "week_number": 1,
                        "day_number": 1,
                        "day": "Día 1",
                        "sort_order": 1,
                        "exercise_name": "Sentadilla",
                        "sets": 1,
                        "repetitions": 5,
                        "weight_kg": 100.0,
                        "rir_rpe": 8.0,
                        "completed_at": None,
                        "lineage_id": "lin-1",
                        "set_details": [
                            {
                                "set_number": 1,
                                "weight_kg": 100.0,
                                "repetitions": 5,
                                "rir_rpe": 8.0,
                            }
                        ],
                    }
                ],
            }

        def activate_version_if_current(self, *_args):
            return {"id": "ver-2", "version_number": 2}

        def list_exercises_for_version(self, version_id):
            list_exercises_calls.append(version_id)
            return [{"id": "new-ex-1", "lineage_id": "lin-1"}]

    class TrackingExerciseRepo:
        def list_catalog(self):
            list_catalog_calls.append(True)
            return [type("Ex", (), {"id": "cat-1", "name": "Sentadilla"})()]

    class FakePRRepo:
        def replace_by_routine_lineage(self, *_args):
            return None

    service = RoutineService(
        routine_repository=TrackingRoutineRepo(),
        trainer_repository=object(),
        exercise_repository=TrackingExerciseRepo(),
        personal_record_repository=FakePRRepo(),
    )

    pending_payload = AthleteRoutineSetsUpdateRequest(
        expected_version_id=version_uuid,
        exercises=[
            AthleteExerciseSetsUpdateRequest(
                exercise_id=exercise_uuid,
                completed=False,
                set_details=[
                    {"set_number": 1, "weight_kg": 102.5, "repetitions": 5, "rir_rpe": 8.0}
                ],
            )
        ],
    )
    asyncio.run(service.update_active_sets(_user(), pending_payload))
    assert list_exercises_calls == []
    assert list_catalog_calls == []

    completed_payload = AthleteRoutineSetsUpdateRequest(
        expected_version_id=version_uuid,
        exercises=[
            AthleteExerciseSetsUpdateRequest(
                exercise_id=exercise_uuid,
                completed=True,
            )
        ],
    )
    res = asyncio.run(service.update_active_sets(_user(), completed_payload))
    assert res.recorded_prs == 1
    assert list_exercises_calls == ["ver-2"]
    assert list_catalog_calls == [True]


def test_personal_record_schema_validations():
    created = PersonalRecordCreateRequest(exercise_name="  Sentadilla  ", weight_kg=100, reps=5)
    assert created.exercise_name == "Sentadilla"

    updated = PersonalRecordUpdateRequest(exercise_name="  Banca  ", weight_kg=80)
    assert updated.exercise_name == "Banca"
    assert PersonalRecordUpdateRequest(exercise_name=None).exercise_name is None

    with pytest.raises(ValidationError):
        PersonalRecordCreateRequest(exercise_name="Sentadilla", weight_kg=100, extra_field="x")
    with pytest.raises(ValidationError):
        PersonalRecordUpdateRequest(weight_kg=100, extra_field="x")

    for bad_weight in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValidationError):
            PersonalRecordCreateRequest(exercise_name="Sentadilla", weight_kg=bad_weight)
        with pytest.raises(ValidationError):
            PersonalRecordUpdateRequest(weight_kg=bad_weight)

    for bad_name in ("   ", " a "):
        with pytest.raises(ValidationError):
            PersonalRecordCreateRequest(exercise_name=bad_name, weight_kg=100)
        with pytest.raises(ValidationError):
            PersonalRecordUpdateRequest(exercise_name=bad_name)


@pytest.mark.parametrize(
    "weak_password",
    [
        "Ab1!",
        "Ab1!" + ("a" * 125),
        "password1!",
        "PASSWORD1!",
        "Password!",
        "Password1",
        "Password1 ",
    ],
)
def test_unified_strong_password_policy_rejects_weak_passwords(weak_password):
    with pytest.raises(ValueError):
        validate_strong_password(weak_password)
    with pytest.raises(ValidationError):
        UserRegisterRequest(
            email="u@example.com",
            password=weak_password,
            first_name="Ana",
            last_name="Gomez",
        )
    with pytest.raises(ValidationError):
        ResetPasswordRequest(token="tok", new_password=weak_password)
    with pytest.raises(ValidationError):
        UserPasswordUpdateRequest(password=weak_password)


def test_strong_password_and_name_validators_and_login_exception():
    assert validate_strong_password("Segura1!") == "Segura1!"
    assert validate_strong_password(" Segura1! ") == " Segura1! "

    reg = UserRegisterRequest(
        email="u@example.com",
        password="Segura1!",
        first_name="  Ana  ",
        last_name="  Gomez  ",
    )
    assert reg.first_name == "Ana"
    assert reg.last_name == "Gomez"
    assert ResetPasswordRequest(token=" tok ", new_password="Segura1!").token == "tok"
    assert UserPasswordUpdateRequest(password="Segura1!").password == "Segura1!"

    upd = UserProfileUpdateRequest(first_name="  Leo  ", last_name="  Perez  ")
    assert upd.first_name == "Leo"
    assert upd.last_name == "Perez"

    for blank in ("", "   "):
        with pytest.raises(ValidationError):
            UserProfileUpdateRequest(first_name=blank)
        with pytest.raises(ValidationError):
            UserProfileUpdateRequest(last_name=blank)
        with pytest.raises(ValidationError):
            UserRegisterRequest(
                email="u@example.com",
                password="Segura1!",
                first_name=blank,
                last_name="Gomez",
            )
        with pytest.raises(ValidationError):
            UserRegisterRequest(
                email="u@example.com",
                password="Segura1!",
                first_name="Ana",
                last_name=blank,
            )

    login = UserLoginRequest(email="legacy@example.com", password="oldpw")
    assert login.password == "oldpw"
    with pytest.raises(ValidationError):
        UserLoginRequest(email="legacy@example.com", password="")
    with pytest.raises(ValidationError):
        UserLoginRequest(email="legacy@example.com", password="a" * 129)


def test_create_app_hides_docs_in_production_and_exposes_in_development(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    prod_client = TestClient(create_app())
    assert prod_client.get("/docs").status_code == 404
    assert prod_client.get("/redoc").status_code == 404
    assert prod_client.get(f"{settings.API_V1_STR}/openapi.json").status_code == 404
    root_prod = prod_client.get("/")
    assert root_prod.status_code == 200
    assert "docs" not in root_prod.json()

    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    dev_client = TestClient(create_app())
    assert dev_client.get("/docs").status_code == 200
    assert dev_client.get("/redoc").status_code == 200
    assert dev_client.get(f"{settings.API_V1_STR}/openapi.json").status_code == 200
    root_dev = dev_client.get("/")
    assert root_dev.status_code == 200
    assert root_dev.json()["docs"] == "/docs"


def test_password_whitespace_is_not_a_symbol_like_dart():
    import pytest
    from app.utils.password_validation import validate_strong_password

    with pytest.raises(ValueError):
        validate_strong_password("Abcdefg1 ")
    with pytest.raises(ValueError):
        validate_strong_password("Abcdefg1\u00a0")
    assert validate_strong_password("Abcdefg1!") == "Abcdefg1!"
