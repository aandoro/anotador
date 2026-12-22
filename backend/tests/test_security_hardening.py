import asyncio
import inspect
import io
import json
import re
import time
import zipfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import jwt
import openpyxl.xml
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from PIL import Image
from starlette.datastructures import UploadFile

from app.api.v1.endpoints.users import upload_my_avatar
from app.core import supabase as supabase_module
from app.core.config import settings
from app.core.security import verify_supabase_jwt
from app.main import app
from app.models.exercise import ExerciseModel
from app.models.personal_record import PersonalRecordModel
from app.repositories.auth_repository import AuthRepository
from app.repositories.exercise_repository import STANDARD_EXERCISES, ExerciseRepository
from app.repositories.personal_record_repository import PersonalRecordRepository
from app.schemas.auth import UserLoginRequest, UserRegisterRequest
from app.schemas.personal_record import PersonalRecordCreateRequest, PersonalRecordUpdateRequest
from app.schemas.user import UserProfileResponse
from app.services.auth_service import (
    REGISTRATION_PENDING_MESSAGE,
    AuthService,
    get_auth_service,
)
from app.services.exercise_service import ExerciseService
from app.services.personal_record_service import PersonalRecordService
from app.services.routine_service import HEADERS, RoutineService
from app.services.user_service import UserService
from app.utils import excel_utils, file_utils


def _make_image(fmt: str, size=(12, 12), exif: bytes | None = None) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", size, color=(20, 120, 200))
    save_kwargs = {"format": fmt}
    if exif is not None:
        save_kwargs["exif"] = exif
    img.save(buf, **save_kwargs)
    return buf.getvalue()


def _make_xlsx_bytes(rows: list[list], sheet_title: str = "Rutina") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_routine_service() -> RoutineService:
    class FakeRoutineRepo:
        def active_routine(self, _athlete_id):
            return {
                "exercises": [
                    {
                        "week_number": 1,
                        "day_number": 1,
                        "day": "=HYPERLINK(\"http://evil\")",
                        "warmup_notes": "  +1+1",
                        "sort_order": 1,
                        "exercise_name": "@SUM(A1:A2)",
                        "rest_seconds": 60,
                        "notes": "-2+3",
                        "sets": 1,
                        "repetitions": 8,
                        "set_details": [
                            {"set_number": 1, "weight_kg": 50.0, "repetitions": "\t=1+1", "rir_rpe": 8.0}
                        ],
                    },
                    {
                        "week_number": 1,
                        "day_number": 2,
                        "day": "\rLUNES",
                        "warmup_notes": "\nMOVILIDAD",
                        "sort_order": 1,
                        "exercise_name": "Sentadilla",
                        "rest_seconds": 60,
                        "notes": "  \t@CMD",
                        "sets": 1,
                        "repetitions": 8,
                        "set_details": [
                            {"set_number": 1, "weight_kg": 50.0, "repetitions": 8, "rir_rpe": 8.0}
                        ],
                    },
                ]
            }

        def activate_version(self, *_args):
            raise AssertionError("No debería activar versiones inválidas")

    class FakeTrainerRepo:
        def has_coach_relationship(self, _coach_id, _athlete_id):
            return True

        def get_profile(self, _athlete_id):
            return {"first_name": "Ari", "last_name": "Athlete"}

    class FakeExerciseRepo:
        def list_catalog(self):
            return [ExerciseModel(id="ex-1", name="=1+1")]

    return RoutineService(
        routine_repository=FakeRoutineRepo(),
        trainer_repository=FakeTrainerRepo(),
        exercise_repository=FakeExerciseRepo(),
        personal_record_repository=object(),
    )


def _coach_user() -> UserProfileResponse:
    return UserProfileResponse(
        id="coach-1",
        email="coach@example.com",
        first_name="C",
        last_name="Coach",
        role="coach",
    )


# 1. Eliminación total de USE_MOCK_AUTH
def test_use_mock_auth_removed_from_settings():
    assert not hasattr(settings, "USE_MOCK_AUTH")


# 2. Repositorios propagan errores, escapan ilike y STANDARD_EXERCISES es inmutable
def test_repositories_propagate_errors_escape_ilike_and_freeze_seed():
    class FailingClient:
        def table(self, _name):
            raise RuntimeError("DB failure")

    pr_repo = PersonalRecordRepository(admin_client=FailingClient())
    with pytest.raises(RuntimeError, match="DB failure"):
        pr_repo.list_by_user_id("u1")
    with pytest.raises(RuntimeError, match="DB failure"):
        pr_repo.create({"user_id": "u1", "exercise_name": "SQ", "weight_kg": 100, "reps": 5, "record_date": date.today()})
    with pytest.raises(RuntimeError, match="DB failure"):
        pr_repo.get_by_id("pr-1")
    with pytest.raises(RuntimeError, match="DB failure"):
        pr_repo.update("pr-1", "u1", {"weight_kg": 110})
    with pytest.raises(RuntimeError, match="DB failure"):
        pr_repo.delete("pr-1", "u1")
    with pytest.raises(RuntimeError, match="DB failure"):
        pr_repo.replace_by_routine_lineage("u1", "lin-1", [])

    ex_repo = ExerciseRepository(admin_client=FailingClient())
    with pytest.raises(RuntimeError, match="DB failure"):
        ex_repo.search_by_name("banca")
    with pytest.raises(RuntimeError, match="DB failure"):
        ex_repo.list_catalog()
    with pytest.raises(RuntimeError, match="DB failure"):
        ex_repo.create("Nuevo")
    with pytest.raises(RuntimeError, match="DB failure"):
        ex_repo.seed_defaults(["Sentadilla"])

    captured = {}

    class CapturingQuery:
        def select(self, *_args):
            return self

        def ilike(self, col, pattern):
            captured["ilike"] = (col, pattern)
            return self

        def limit(self, _n):
            return self

        def execute(self):
            return SimpleNamespace(data=[])

    class EmptyClient:
        def table(self, name):
            assert name == "exercises"
            return CapturingQuery()

    res = ExerciseRepository(admin_client=EmptyClient()).search_by_name(r"foo\bar%baz_qux")
    assert res == []
    assert captured["ilike"] == ("name", r"%foo\\bar\%baz\_qux%")

    class DuplicateError(Exception):
        code = "23505"

    class DuplicateClient:
        def table(self, _name):
            raise DuplicateError("duplicate key")

    with pytest.raises(ValueError, match="ya existe"):
        ExerciseRepository(admin_client=DuplicateClient()).create("Sentadilla Trasera")

    assert isinstance(STANDARD_EXERCISES, tuple)
    with pytest.raises(TypeError):
        STANDARD_EXERCISES[0]["name"] = "Mutated"


# 3. Clientes efímeros y OTP aislado
def test_ephemeral_supabase_client_and_auth_repository_isolation(monkeypatch):
    calls = []

    def fake_create_client(url, key, options=None):
        instance = SimpleNamespace(url=url, key=key, options=options, auth=SimpleNamespace())
        calls.append(instance)
        return instance

    monkeypatch.setattr(supabase_module, "create_client", fake_create_client)
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_KEY", "anon-key")

    c1 = supabase_module.create_ephemeral_supabase_client()
    c2 = supabase_module.create_ephemeral_supabase_client()
    assert c1 is not c2
    assert c1.options.auto_refresh_token is False
    assert c1.options.persist_session is False

    created_clients = []

    def make_client(session=object()):
        events = []

        class FakeAuth:
            def verify_otp(self, payload):
                events.append(("verify_otp", payload))
                return SimpleNamespace(session=session)

            def update_user(self, payload):
                events.append(("update_user", payload))

            def sign_up(self, _payload):
                events.append(("sign_up",))
                return SimpleNamespace()

            def sign_in_with_password(self, _payload):
                events.append(("sign_in",))
                return SimpleNamespace()

            def refresh_session(self, _token):
                events.append(("refresh",))
                return SimpleNamespace()

            def reset_password_for_email(self, _email, _opts):
                events.append(("reset_email",))
                return SimpleNamespace()

        client_obj = SimpleNamespace(auth=FakeAuth(), events=events)
        created_clients.append(client_obj)
        return client_obj

    repo = AuthRepository(client_factory=make_client)
    repo.reset_password_with_otp("tok-1", "Pass12345!")
    repo.reset_password_with_otp("tok-2", "Pass67890!")
    assert len(created_clients) == 2
    assert created_clients[0] is not created_clients[1]
    assert [e[0] for e in created_clients[0].events] == ["verify_otp", "update_user"]
    assert [e[0] for e in created_clients[1].events] == ["verify_otp", "update_user"]

    no_session_clients = []

    def make_no_session_client():
        obj = make_client(session=None)
        no_session_clients.append(obj)
        return obj

    with pytest.raises(ValueError, match="inválido o expirado"):
        AuthRepository(client_factory=make_no_session_client).reset_password_with_otp("bad", "Pass12345!")
    assert [e[0] for e in no_session_clients[0].events] == ["verify_otp"]

    before = len(created_clients)
    repo.sign_up("a@b.com", "pw12345", {})
    repo.sign_in_with_password("a@b.com", "pw12345")
    repo.refresh_session("rt")
    repo.reset_password_for_email("a@b.com", "https://app/reset")
    assert len(created_clients) == before + 4
    assert len({id(c) for c in created_clients[before:]}) == 4


# 4. JWT estricto
def test_strict_jwt_validation(monkeypatch):
    secret = "super-secret-jwt-key-that-must-never-leak-123456"
    url = "https://proj.supabase.co"
    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", secret)
    monkeypatch.setattr(settings, "SUPABASE_URL", url)
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")

    now = int(time.time())
    base = {
        "sub": "user-123",
        "exp": now + 600,
        "aud": "authenticated",
        "iss": f"{url}/auth/v1",
    }

    bad_payloads = [
        {k: v for k, v in base.items() if k != "aud"},
        {**base, "aud": "anon"},
        {**base, "iss": "https://evil.supabase.co/auth/v1"},
        {k: v for k, v in base.items() if k != "exp"},
        {k: v for k, v in base.items() if k != "sub"},
        {**base, "sub": "   "},
    ]
    for bad in bad_payloads:
        tok = jwt.encode(bad, secret, algorithm="HS256")
        with pytest.raises(HTTPException) as exc:
            verify_supabase_jwt(tok)
        assert exc.value.status_code == 401
        assert exc.value.detail == "Token inválido"
        assert secret not in exc.value.detail

    wrong_sig = jwt.encode(base, "wrong-secret-key-09876543210987654321", algorithm="HS256")
    with pytest.raises(HTTPException) as exc:
        verify_supabase_jwt(wrong_sig)
    assert exc.value.status_code == 401
    assert exc.value.detail == "Token inválido"

    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", "")
    with pytest.raises(HTTPException) as exc_secret:
        verify_supabase_jwt(wrong_sig)
    assert exc_secret.value.status_code == 500
    assert "SUPABASE_JWT_SECRET" not in exc_secret.value.detail

    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", secret)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "SUPABASE_URL", "")
    with pytest.raises(HTTPException) as exc_prod:
        verify_supabase_jwt(wrong_sig)
    assert exc_prod.value.status_code == 500
    assert "SUPABASE_URL" not in exc_prod.value.detail


# 5. Avatares
def test_avatar_validation_exif_stripping_paths_and_bounded_read(monkeypatch):
    exif = Image.Exif()
    exif[274] = 6  # Orientation
    exif[271] = "SecretCamera"  # Make
    jpeg_with_exif = _make_image("JPEG", size=(20, 10), exif=exif.tobytes())

    sanitized, mime, ext = file_utils.validate_and_sanitize_image(jpeg_with_exif)
    assert (mime, ext) == ("image/jpeg", "jpg")
    with Image.open(io.BytesIO(sanitized)) as out_img:
        assert len(out_img.getexif()) == 0
        assert out_img.size == (10, 20)

    for fmt, expected in (("PNG", ("image/png", "png")), ("WEBP", ("image/webp", "webp"))):
        out, out_mime, out_ext = file_utils.validate_and_sanitize_image(_make_image(fmt))
        assert out and (out_mime, out_ext) == expected

    for bad_bytes in (b"fakebytes", b"%PDF-1.4\n", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"):
        with pytest.raises(HTTPException) as exc:
            file_utils.validate_and_sanitize_image(bad_bytes)
        assert exc.value.status_code == 400

    monkeypatch.setattr(file_utils, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(HTTPException) as exc_px:
        file_utils.validate_and_sanitize_image(_make_image("PNG", size=(12, 12)))
    assert exc_px.value.status_code == 400

    with pytest.raises(HTTPException) as exc_big:
        file_utils.validate_and_sanitize_image(b"x" * (file_utils.MAX_IMAGE_SIZE_BYTES + 1))
    assert exc_big.value.status_code == 413

    with pytest.raises(ValueError):
        file_utils.generate_storage_file_path("user-1", "svg")
    with pytest.raises(ValueError):
        file_utils.generate_storage_file_path("user/../../etc", "png")
    with pytest.raises(ValueError):
        file_utils.generate_storage_file_path("user..1", "jpg")

    read_sizes = []

    class SpyUpload:
        filename = "avatar.png"
        content_type = "image/png"

        async def read(self, size=-1):
            read_sizes.append(size)
            return _make_image("PNG")

    class FakeUserService:
        async def upload_avatar(self, **kwargs):
            return UserProfileResponse(
                id=kwargs["user_id"],
                email="u@example.com",
                first_name="U",
                last_name="Test",
                role="athlete",
            )

    asyncio.run(
        upload_my_avatar(
            file=SpyUpload(),
            current_user=_coach_user(),
            service=FakeUserService(),
        )
    )
    assert read_sizes == [file_utils.MAX_IMAGE_SIZE_BYTES + 1]


# 6. XLSX hardening
def test_xlsx_defusedxml_formula_sanitization_and_limits():
    assert openpyxl.xml.DEFUSEDXML is True

    service = _make_routine_service()
    exported_bytes, _ = asyncio.run(service.export(_coach_user(), "athlete-1"))
    wb = load_workbook(io.BytesIO(exported_bytes))

    catalog_cell = wb["Catalogo_Ejercicios"]["A2"]
    assert catalog_cell.value == "'=1+1"
    assert catalog_cell.data_type == "s"

    assert excel_utils.sanitize_excel_cell("\rLUNES") == "'\rLUNES"

    rutina = wb["Rutina"]
    for coord, expected in (
        ("C2", "'=HYPERLINK(\"http://evil\")"),
        ("D2", "'  +1+1"),
        ("F2", "'@SUM(A1:A2)"),
        ("H2", "'-2+3"),
        ("J2", "'\t=1+1"),
        ("C3", "'\nLUNES"),  # XML 1.0 normaliza \r a \n al re-leer el XLSX
        ("D3", "'\nMOVILIDAD"),
        ("H3", "'  \t@CMD"),
    ):
        cell = rutina[coord]
        assert cell.value == expected
        assert cell.data_type == "s"
    assert rutina["J3"].value == 8

    # XXE / DOCTYPE rejected with 422
    valid_xlsx = _make_xlsx_bytes([HEADERS])
    xxe_buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(valid_xlsx), "r") as zin, zipfile.ZipFile(xxe_buf, "w") as zout:
        for info in zin.infolist():
            content = zin.read(info.filename)
            if info.filename == "xl/workbook.xml":
                content = (
                    b'<?xml version="1.0"?>'
                    b'<!DOCTYPE foo [<!ENTITY xxe "boom">]>'
                    + content.replace(b'<?xml version="1.0" ?>', b"")
                )
            zout.writestr(info, content)
    with pytest.raises(HTTPException) as exc_xxe:
        asyncio.run(
            service.import_file(_coach_user(), "athlete-1", UploadFile(filename="x.xlsx", file=io.BytesIO(xxe_buf.getvalue())))
        )
    assert exc_xxe.value.status_code == 422

    # Non-ZIP rejected with 422
    with pytest.raises(HTTPException) as exc_nozip:
        asyncio.run(
            service.import_file(_coach_user(), "athlete-1", UploadFile(filename="x.xlsx", file=io.BytesIO(b"not a zip")))
        )
    assert exc_nozip.value.status_code == 422

    # Too many ZIP entries -> 413
    many_entries_buf = io.BytesIO()
    with zipfile.ZipFile(many_entries_buf, "w") as zf:
        for idx in range(excel_utils.MAX_ZIP_ENTRIES + 1):
            zf.writestr(f"e{idx}.txt", b"a")
    with pytest.raises(HTTPException) as exc_entries:
        asyncio.run(
            service.import_file(_coach_user(), "athlete-1", UploadFile(filename="m.xlsx", file=io.BytesIO(many_entries_buf.getvalue())))
        )
    assert exc_entries.value.status_code == 413

    # Decompression bomb exceeding MAX_UNCOMPRESSED_XLSX_BYTES -> 413
    bomb_buf = io.BytesIO()
    with zipfile.ZipFile(bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/big.xml", b"0" * (excel_utils.MAX_UNCOMPRESSED_XLSX_BYTES + 1024))
    assert len(bomb_buf.getvalue()) < 100_000
    with pytest.raises(HTTPException) as exc_bomb:
        asyncio.run(
            service.import_file(_coach_user(), "athlete-1", UploadFile(filename="b.xlsx", file=io.BytesIO(bomb_buf.getvalue())))
        )
    assert exc_bomb.value.status_code == 413

    # Too many rows -> 413
    too_many_rows = _make_xlsx_bytes([["a"] for _ in range(excel_utils.MAX_XLSX_ROWS + 1)])
    with pytest.raises(HTTPException) as exc_rows:
        asyncio.run(
            service.import_file(_coach_user(), "athlete-1", UploadFile(filename="r.xlsx", file=io.BytesIO(too_many_rows)))
        )
    assert exc_rows.value.status_code == 413

    # Too many cols -> 413
    too_many_cols = _make_xlsx_bytes([["a"] * (excel_utils.MAX_XLSX_COLS + 1)])
    with pytest.raises(HTTPException) as exc_cols:
        asyncio.run(
            service.import_file(_coach_user(), "athlete-1", UploadFile(filename="c.xlsx", file=io.BytesIO(too_many_cols)))
        )
    assert exc_cols.value.status_code == 413

    # No assert statement left in import_file and invalid headers return 422
    assert "assert " not in inspect.getsource(RoutineService.import_file)
    bad_headers = _make_xlsx_bytes([["ColA", "ColB"]])
    with pytest.raises(HTTPException) as exc_hdr:
        asyncio.run(
            service.import_file(_coach_user(), "athlete-1", UploadFile(filename="h.xlsx", file=io.BytesIO(bad_headers)))
        )
    assert exc_hdr.value.status_code == 422


# 7. Anti-enumeración en AuthService.register y POST /api/v1/auth/register
def test_register_anti_enumeration():
    payload = UserRegisterRequest(
        email="someone@example.com",
        password="Password123!",
        first_name="Ana",
        last_name="Test",
    )

    # Caso A: usuario nuevo sin sesión
    upsert_calls_new = []

    class NewUserAuthRepo:
        def sign_up(self, **_kwargs):
            return SimpleNamespace(user=SimpleNamespace(id="u-new", identities=[{"id": "id-1"}]), session=None)

    class TrackingUserRepo:
        def __init__(self, target):
            self.target = target

        def get_profile_by_id(self, _user_id):
            self.target.append("get")
            return None

        def upsert_profile(self, data):
            self.target.append("upsert")
            return SimpleNamespace(model_dump=lambda: data)

    res_new = asyncio.run(AuthService(NewUserAuthRepo(), TrackingUserRepo(upsert_calls_new)).register(payload))
    assert upsert_calls_new == ["get", "upsert"]

    # Caso B: identities == [] (no debe consultar ni crear perfil)
    calls_existing_identities = []

    class EmptyIdentitiesAuthRepo:
        def sign_up(self, **_kwargs):
            return SimpleNamespace(user=SimpleNamespace(id="u-existing", identities=[]), session=None)

    res_empty_id = asyncio.run(
        AuthService(EmptyIdentitiesAuthRepo(), TrackingUserRepo(calls_existing_identities)).register(payload)
    )
    assert calls_existing_identities == []

    # Caso C: error de usuario duplicado
    calls_dup_err = []

    class DuplicateAuthRepo:
        def sign_up(self, **_kwargs):
            raise RuntimeError("User already registered")

    res_dup = asyncio.run(
        AuthService(DuplicateAuthRepo(), TrackingUserRepo(calls_dup_err)).register(payload)
    )
    assert calls_dup_err == []

    for res in (res_new, res_empty_id, res_dup):
        assert res.access_token is None
        assert res.refresh_token is None
        assert res.expires_in is None
        assert res.user is None
        assert res.message == REGISTRATION_PENDING_MESSAGE
    assert res_new.model_dump() == res_empty_id.model_dump() == res_dup.model_dump()

    app.dependency_overrides[get_auth_service] = lambda: AuthService(
        DuplicateAuthRepo(), TrackingUserRepo([])
    )
    try:
        http_res = TestClient(app).post(
            "/api/v1/auth/register",
            json=payload.model_dump(),
        )
        assert http_res.status_code == 201
        body = http_res.json()
        assert body["user"] is None
        assert body["message"] == REGISTRATION_PENDING_MESSAGE
    finally:
        app.dependency_overrides.clear()


# 8. Sanitización de str(e) en servicios
def test_services_do_not_leak_exception_strings():
    secret_msg = "FATAL: secret db password leaked"

    class BoomAuthRepo:
        def sign_up(self, **_kwargs):
            raise RuntimeError(secret_msg)

        def sign_in_with_password(self, **_kwargs):
            raise RuntimeError(secret_msg)

        def refresh_session(self, _token):
            raise RuntimeError(secret_msg)

        def reset_password_with_otp(self, _token, _pw):
            raise RuntimeError(secret_msg)

    auth_service = AuthService(auth_repo=BoomAuthRepo(), user_repo=object())
    for coro in (
        auth_service.register(
            UserRegisterRequest(email="a@b.com", password="Password123!", first_name="A", last_name="B")
        ),
        auth_service.login(UserLoginRequest(email="a@b.com", password="password123")),
        auth_service.reset_password("tok", "NewPassword123!"),
    ):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(coro)
        assert secret_msg not in str(exc.value.detail)

    class BoomUserRepo:
        def upload_avatar(self, **_kwargs):
            raise RuntimeError(secret_msg)

    user_service = UserService(user_repo=BoomUserRepo(), auth_repo=object())
    with pytest.raises(HTTPException) as exc_user:
        asyncio.run(
            user_service.upload_avatar("user-1", _make_image("PNG"), "a.png", "image/png")
        )
    assert exc_user.value.status_code == 500
    assert secret_msg not in str(exc_user.value.detail)

    class BoomPrRepo:
        def list_by_user_id(self, _uid):
            raise RuntimeError(secret_msg)

        def create(self, _data):
            raise RuntimeError(secret_msg)

        def get_by_id(self, _id):
            raise RuntimeError(secret_msg)

        def update(self, _id, _uid, _data):
            raise RuntimeError(secret_msg)

        def delete(self, _id, _uid):
            raise RuntimeError(secret_msg)

    pr_service = PersonalRecordService(record_repo=BoomPrRepo(), routine_repo=object())
    for coro, expected_status in (
        (pr_service.get_user_records("u1"), 503),
        (pr_service.get_progression_summary("u1"), 503),
        (pr_service.create_record("u1", PersonalRecordCreateRequest(exercise_name="SQ", weight_kg=100, reps=5)), 500),
        (pr_service.update_record("pr-1", "u1", PersonalRecordUpdateRequest(weight_kg=105)), 503),
        (pr_service.delete_record("pr-1", "u1"), 503),
    ):
        with pytest.raises(HTTPException) as exc_pr:
            asyncio.run(coro)
        assert exc_pr.value.status_code == expected_status
        assert secret_msg not in str(exc_pr.value.detail)

    class ExistsPrRepo:
        def get_by_id(self, _id):
            return PersonalRecordModel(
                id="pr-1", user_id="u1", exercise_name="SQ", weight_kg=100, reps=5, record_date=date.today()
            )

        def update(self, _id, _uid, _data):
            raise RuntimeError(secret_msg)

        def delete(self, _id, _uid):
            raise RuntimeError(secret_msg)

    pr_service_mut = PersonalRecordService(record_repo=ExistsPrRepo(), routine_repo=object())
    for coro in (
        pr_service_mut.update_record("pr-1", "u1", PersonalRecordUpdateRequest(weight_kg=105)),
        pr_service_mut.delete_record("pr-1", "u1"),
    ):
        with pytest.raises(HTTPException) as exc_mut:
            asyncio.run(coro)
        assert exc_mut.value.status_code == 500
        assert secret_msg not in str(exc_mut.value.detail)

    class BoomExRepo:
        def search_by_name(self, _q):
            raise RuntimeError(secret_msg)

        def create(self, _name):
            raise RuntimeError(secret_msg)

        def seed_defaults(self):
            raise RuntimeError(secret_msg)

    ex_service = ExerciseService(exercise_repo=BoomExRepo())
    for coro, expected_status in (
        (ex_service.search_exercises("banca"), 503),
        (ex_service.seed_default_exercises(), 503),
        (ex_service.create_exercise("Nuevo"), 500),
    ):
        with pytest.raises(HTTPException) as exc_ex:
            asyncio.run(coro)
        assert exc_ex.value.status_code == expected_status
        assert secret_msg not in str(exc_ex.value.detail)


# 9. Regex CORS en render.yaml y backend/.env.example
def test_cors_origin_regex_in_render_and_env_example():
    repo_root = Path(__file__).resolve().parents[2]
    render_text = (repo_root / "render.yaml").read_text(encoding="utf-8")
    env_example_text = (repo_root / "backend" / ".env.example").read_text(encoding="utf-8")

    render_match = re.search(
        r"key:\s*BACKEND_CORS_ORIGIN_REGEX\s*\n\s*value:\s*(\".*\")",
        render_text,
    )
    env_match = re.search(
        r"^BACKEND_CORS_ORIGIN_REGEX=(\".*\")$",
        env_example_text,
        re.MULTILINE,
    )
    assert render_match is not None
    assert env_match is not None

    render_regex = json.loads(render_match.group(1))
    env_regex = json.loads(env_match.group(1))
    assert render_regex == env_regex

    compiled = re.compile(render_regex)
    for allowed in (
        "https://anotador-swart.vercel.app",
        "https://anotador-git-feat-x.vercel.app",
        "http://localhost:3000",
    ):
        assert compiled.match(allowed), f"Should allow {allowed}"
    for denied in (
        "https://evil.vercel.app",
        "https://anotador.evil.vercel.app",
    ):
        assert not compiled.match(denied), f"Should deny {denied}"


def test_avatar_endpoint_returns_413_when_payload_exceeds_limit():
    from app.core.security import get_current_user
    from app.services.user_service import get_user_service

    class FakeUserRepo:
        pass

    app.dependency_overrides[get_current_user] = lambda: _coach_user()
    app.dependency_overrides[get_user_service] = lambda: UserService(
        user_repo=FakeUserRepo(),
        auth_repo=object(),
    )
    try:
        oversized = b"x" * (file_utils.MAX_IMAGE_SIZE_BYTES + 1)
        response = TestClient(app).post(
            "/api/v1/users/me/avatar",
            files={"file": ("huge.png", oversized, "image/png")},
        )
        assert response.status_code == 413
    finally:
        app.dependency_overrides.clear()


def test_validate_xlsx_zip_rejects_encrypted_entries():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("xl/workbook.xml", b"<workbook/>")
    raw = bytearray(buf.getvalue())
    # Activar el bit de cifrado (0x1) en el local file header y central directory header
    local_idx = raw.index(b"PK\x03\x04")
    raw[local_idx + 6] |= 0x01
    cd_idx = raw.index(b"PK\x01\x02")
    raw[cd_idx + 8] |= 0x01

    with pytest.raises(excel_utils.InvalidExcelError, match="cifradas"):
        excel_utils.validate_xlsx_zip(bytes(raw))

