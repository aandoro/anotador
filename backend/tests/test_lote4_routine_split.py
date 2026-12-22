import ast
import asyncio
import io
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from openpyxl import load_workbook

import app.schemas.trainer as trainer_schemas
from app.schemas.routine import AthleteRoutineSetsUpdateRequest
from app.services.routine_pr_sync_service import RoutinePrSyncService
from app.services.trainer_service import TrainerService
from app.utils.routine_workbook import (
    BASE_HEADERS,
    DEFAULT_SET_COUNT,
    HEADERS,
    LEGACY_HEADERS,
    build_routine_export_workbook,
    detect_set_header_count,
    has_visual_week_marker,
    normalized_label,
    parse_legacy_routine_rows,
    parse_structured_routine_rows,
    parse_visual_routine_rows,
    safe_athlete_filename_slug,
    set_headers,
    trim_trailing_blanks,
)

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_routine_workbook_helpers_and_roundtrip():
    assert safe_athlete_filename_slug("Ángel López!") == "angel-lopez"
    assert safe_athlete_filename_slug("   ") == "atleta"
    assert trim_trailing_blanks(["a", None, "  ", ""]) == ["a"]
    assert normalized_label("  Día  1 —  SESIÓN ") == "dia 1 sesion"
    assert has_visual_week_marker([("SEMANA 2",)]) is True
    assert has_visual_week_marker([("Sin marcador",)]) is False
    assert detect_set_header_count(HEADERS) == DEFAULT_SET_COUNT
    assert detect_set_header_count(BASE_HEADERS + set_headers(6)) == 6
    assert detect_set_header_count(LEGACY_HEADERS) is None

    catalog = [SimpleNamespace(name="Sentadilla")]
    routine = {
        "exercises": [
            {
                "week_number": 1,
                "day_number": 1,
                "day": "LUNES",
                "warmup_notes": "Movilidad",
                "sort_order": 1,
                "exercise_name": "Sentadilla",
                "sets": 1,
                "repetitions": 8,
                "weight_kg": 100.0,
                "rir_rpe": 8.0,
                "rest_seconds": 120,
                "notes": "Pausa",
                "set_details": [
                    {
                        "set_number": 1,
                        "weight_kg": 100.0,
                        "repetitions": "8-10",
                        "rir_rpe": 8.0,
                    }
                ],
            }
        ]
    }
    raw = build_routine_export_workbook(catalog, routine)
    wb = load_workbook(io.BytesIO(raw))
    assert wb.sheetnames == ["Rutina", "Catalogo_Ejercicios"]
    rows = list(wb["Rutina"].iter_rows(values_only=True))
    assert list(rows[0]) == HEADERS
    assert rows[1][5] == "Sentadilla"
    assert rows[1][9] == "8-10"


def test_routine_workbook_parsers_legacy_structured_and_visual():
    legacy_rows = [("Lunes", 1, "Sentadilla", 3, 5, 100, 8, 120, "Nota")]
    parsed_legacy, legacy_errors = parse_legacy_routine_rows(legacy_rows, {"Sentadilla"})
    assert legacy_errors == []
    assert parsed_legacy[0]["sets"] == 3
    assert parsed_legacy[0]["rest_seconds"] == 120

    structured_rows = [
        (1, 1, "Push", "Movilidad", 1, "Press Banca", "2 min", "Controlado", 80, "8-10", 8)
    ]
    parsed_struct, struct_errors = parse_structured_routine_rows(structured_rows, 1)
    assert struct_errors == []
    assert parsed_struct[0]["rest_seconds"] == 120
    assert parsed_struct[0]["set_details"][0]["repetitions"] == "8-10"

    visual_rows = [
        ("SEMANA 1", None, None, None, None, None),
        ("DIA 1", None, None, None, None, None),
        ("Entrada en calor: Bici 5 min", None, None, None, None, None),
        ("Descanso entre series", "Orden del ejercicio", "FUERZA", "Serie 1", None, None),
        (None, None, None, "KG", "Repeticiones", "RPE"),
        (2, 1, "Sentadilla", 100, 5, 8),
    ]
    parsed_visual, visual_errors = parse_visual_routine_rows(visual_rows)
    assert visual_errors == []
    assert parsed_visual[0]["exercise_name"] == "Sentadilla"
    assert parsed_visual[0]["warmup_notes"] == "Bici 5 min"


def test_routine_pr_sync_service_merge_and_sync_behavior():
    ex_id = str(uuid4())
    version_id = str(uuid4())
    lineage_id = "lin-1"

    class FakeRoutineRepo:
        def list_exercises_for_version(self, _vid):
            return [{"id": "new-ex-id", "lineage_id": lineage_id}]

    class FakeExerciseRepo:
        def __init__(self):
            self.calls = 0

        def list_catalog(self):
            self.calls += 1
            return [SimpleNamespace(id="cat-1", name="Sentadilla")]

    class FakeRecordRepo:
        def __init__(self):
            self.replaced = []

        def replace_by_routine_lineage(self, user_id, lin_id, records):
            self.replaced.append((user_id, lin_id, records))

    active_exercises = [
        {
            "id": ex_id,
            "lineage_id": lineage_id,
            "week_number": 1,
            "day_number": 1,
            "day": "Lunes",
            "sort_order": 1,
            "exercise_name": "Sentadilla",
            "sets": 2,
            "repetitions": 5,
            "weight_kg": 100.0,
            "rir_rpe": 8.0,
            "completed_at": None,
            "set_details": [
                {"set_number": 1, "weight_kg": 100.0, "repetitions": "5-8", "rir_rpe": 8.0},
                {"set_number": 2, "weight_kg": 110.0, "repetitions": "5-8", "rir_rpe": 9.0},
            ],
        }
    ]

    # Sin completar: no debe consultar catálogo ni generar PRs
    exercise_repo = FakeExerciseRepo()
    record_repo = FakeRecordRepo()
    sync_service = RoutinePrSyncService(
        routine_repository=FakeRoutineRepo(),
        exercise_repository=exercise_repo,
        personal_record_repository=record_repo,
    )
    pending_payload = AthleteRoutineSetsUpdateRequest.model_validate(
        {
            "expected_version_id": version_id,
            "exercises": [
                {
                    "exercise_id": ex_id,
                    "set_details": [
                        {"set_number": 1, "weight_kg": 100.0, "repetitions": 6, "rir_rpe": 8.0},
                        {"set_number": 2, "weight_kg": 105.0, "repetitions": 6, "rir_rpe": 8.5},
                    ],
                }
            ],
        }
    )
    merged_pending, candidates_pending, updated = sync_service.merge_athlete_exercise_updates(
        active_exercises, pending_payload
    )
    assert updated == 1
    assert merged_pending[0]["set_details"][0]["target_repetitions"] == "5-8"
    assert asyncio.run(sync_service.sync_personal_records("u1", version_id, candidates_pending)) == 0
    assert exercise_repo.calls == 0

    # Completado: elige mejor set por reps y preserva target_*
    completed_payload = AthleteRoutineSetsUpdateRequest.model_validate(
        {
            "expected_version_id": version_id,
            "exercises": [
                {
                    "exercise_id": ex_id,
                    "completed": True,
                    "set_details": [
                        {"set_number": 1, "weight_kg": 100.0, "repetitions": 5, "rir_rpe": 8.0},
                        {"set_number": 2, "weight_kg": 115.0, "repetitions": 5, "rir_rpe": 9.0},
                    ],
                }
            ],
        }
    )
    merged_done, candidates_done, _ = sync_service.merge_athlete_exercise_updates(
        active_exercises, completed_payload
    )
    assert merged_done[0]["completed_at"] is not None
    recorded = asyncio.run(sync_service.sync_personal_records("u1", version_id, candidates_done))
    assert recorded == 1
    assert exercise_repo.calls == 1
    assert record_repo.replaced[0][2][0]["weight_kg"] == 115.0
    assert record_repo.replaced[0][2][0]["exercise_id"] == "cat-1"
    assert record_repo.replaced[0][2][0]["routine_exercise_id"] == "new-ex-id"


def test_dead_invitation_code_removed_and_layer_rules_hold():
    assert not hasattr(trainer_schemas, "InvitationCreateRequest")
    assert not hasattr(trainer_schemas, "InvitationCreateResponse")
    for dead_method in ("search", "invite", "accept_invitation"):
        assert not hasattr(TrainerService, dead_method)

    def imported_modules(path: Path) -> set[str]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        mods: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    mods.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods.add(node.module)
        return mods

    workbook_imports = imported_modules(BACKEND_ROOT / "app/utils/routine_workbook.py")
    for forbidden in ("fastapi", "supabase", "app.core.supabase", "app.repositories", "app.services"):
        assert not any(m == forbidden or m.startswith(f"{forbidden}.") for m in workbook_imports)

    for svc_rel in ("app/services/routine_service.py", "app/services/routine_pr_sync_service.py"):
        svc_imports = imported_modules(BACKEND_ROOT / svc_rel)
        for forbidden in ("supabase", "app.core.supabase"):
            assert not any(m == forbidden or m.startswith(f"{forbidden}.") for m in svc_imports)
