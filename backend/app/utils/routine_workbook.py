import io
import math
import re
import unicodedata
from typing import Any

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from app.utils.excel_utils import sanitize_excel_cell
from app.utils.routine_parsing import parse_coach_repetitions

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


def set_headers(count: int) -> list[str]:
    return [
        header
        for set_number in range(1, count + 1)
        for header in (
            f"Serie {set_number} - KG",
            f"Serie {set_number} - Repeticiones",
            f"Serie {set_number} - RPE",
        )
    ]


HEADERS = BASE_HEADERS + set_headers(DEFAULT_SET_COUNT)


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def safe_athlete_filename_slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    result = re.sub(r"[^a-zA-Z0-9]+", "-", normalized).strip("-").lower()
    return result or "atleta"


def trim_trailing_blanks(values: list[Any]) -> list[Any]:
    while values and _blank(values[-1]):
        values.pop()
    return values


def normalized_label(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    normalized = unicodedata.normalize("NFKD", value)
    normalized = normalized.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"\s+", " ", normalized).strip()


def has_visual_week_marker(rows: list[tuple]) -> bool:
    return any(
        re.search(r"\bsemana\s*\d+\b", normalized_label(value))
        for row in rows
        for value in row
    )


def _rest_minutes(value: Any) -> float | None:
    if _blank(value):
        return None
    if _number(value):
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


def detect_set_header_count(headers: list[Any]) -> int | None:
    if headers[:len(BASE_HEADERS)] != BASE_HEADERS:
        return None
    trailing = headers[len(BASE_HEADERS):]
    if not trailing or len(trailing) % 3 != 0:
        return None
    set_count = len(trailing) // 3
    return set_count if trailing == set_headers(set_count) else None


def build_routine_export_workbook(catalog: list[Any], routine: Any) -> bytes:
    """Construye el archivo XLSX exportable de la rutina activa y su catálogo."""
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
            (len(item.get("set_details") or []) for item in exercises),
            default=0,
        ),
    )
    headers = BASE_HEADERS + set_headers(set_count)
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
                (value for value in set_details if value["set_number"] == set_number),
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


def parse_legacy_routine_rows(
    rows: list[tuple], valid_names: set[str]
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
        if all(_blank(value) for value in values + extra_values):
            continue
        row_error_start = len(errors)
        if any(not _blank(value) for value in extra_values):
            error(row_number, "columnas", "La fila contiene columnas adicionales.")
        day, order, exercise, sets, reps, weight, rir_rpe, rest, notes = values
        if not isinstance(day, str) or not day.strip():
            error(row_number, "Día", "Debe ser texto no vacío.")
        if not _number(order) or int(order) != order or order <= 0:
            error(row_number, "Orden", "Debe ser un entero positivo.")
        if not isinstance(exercise, str) or exercise not in valid_names:
            error(row_number, "Ejercicio", "Debe coincidir exactamente con un ejercicio del catálogo.")
        if not _number(sets) or int(sets) != sets or sets <= 0:
            error(row_number, "Series", "Debe ser un entero positivo.")
        if not _number(reps) or int(reps) != reps or reps <= 0:
            error(row_number, "Repeticiones", "Debe ser un entero positivo.")
        if not _number(weight) or weight < 0:
            error(row_number, "Peso (kg)", "Debe ser un número mayor o igual a cero.")
        if not _blank(rir_rpe) and not _number(rir_rpe):
            error(row_number, "RIR/RPE", "Debe ser un número.")
        if not _blank(rest) and (
            not _number(rest) or int(rest) != rest or rest < 0
        ):
            error(row_number, "Descanso (seg)", "Debe ser un entero mayor o igual a cero.")
        if not _blank(notes) and not isinstance(notes, str):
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
                "rir_rpe": float(rir_rpe) if not _blank(rir_rpe) else None,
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
            "rir_rpe": float(rir_rpe) if not _blank(rir_rpe) else None,
            "rest_seconds": int(rest) if not _blank(rest) else None,
            "notes": notes.strip() if isinstance(notes, str) and notes.strip() else None,
            "warmup_notes": None,
            "set_details": set_details,
        })
    return parsed, errors


def parse_structured_routine_rows(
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
        if all(_blank(value) for value in values + extra_values):
            continue
        row_error_start = len(errors)
        if any(not _blank(value) for value in extra_values):
            error(row_number, "columnas", "La fila contiene columnas adicionales.")

        week_number, day_number, day, warmup_notes, order, exercise, rest, notes = values[:base_count]
        for value, field in ((week_number, "Semana"), (day_number, "Día"), (order, "Orden")):
            if not _number(value) or int(value) != value or value <= 0:
                error(row_number, field, "Debe ser un entero positivo.")
        if not isinstance(day, str) or not day.strip():
            error(row_number, "Sesión", "Debe ser texto no vacío.")
        if not _blank(warmup_notes) and not isinstance(warmup_notes, str):
            error(row_number, "Entrada en calor", "Debe ser texto.")
        if not isinstance(exercise, str) or not exercise.strip():
            error(row_number, "Ejercicio", "Debe ser texto no vacío.")
        rest_minutes = _rest_minutes(rest)
        if not _blank(rest) and (rest_minutes is None or rest_minutes < 0):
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
        if not _blank(notes) and not isinstance(notes, str):
            error(row_number, "Notas", "Debe ser texto.")

        set_details: list[dict[str, Any]] = []
        found_empty_set = False
        set_values = values[base_count:]
        for set_number in range(1, set_count + 1):
            weight, repetitions, rir_rpe = set_values[(set_number - 1) * 3:set_number * 3]
            if all(_blank(value) for value in (weight, repetitions, rir_rpe)):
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
            if not _blank(weight):
                if not _number(weight) or weight < 0:
                    error(row_number, f"Serie {set_number} - KG", "Debe ser un número mayor o igual a cero.")
                    valid_set = False
                else:
                    parsed_weight = float(weight)

            parsed_reps: int | str | None = None
            if _blank(repetitions):
                error(row_number, f"Serie {set_number} - Repeticiones", "Las repeticiones son obligatorias.")
                valid_set = False
            else:
                try:
                    parsed_reps, _ = parse_coach_repetitions(repetitions)
                except ValueError as exc:
                    error(row_number, f"Serie {set_number} - Repeticiones", str(exc))
                    valid_set = False

            parsed_rpe: float | None = None
            if not _blank(rir_rpe):
                if not _number(rir_rpe) or rir_rpe < 1 or rir_rpe > 10:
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
        session = sessions.get((exercise["week_number"], exercise["day_number"]))
        if session:
            exercise["warmup_notes"] = session[1]
    return parsed, errors


def _visual_header(
    rows: list[tuple], row_index: int
) -> tuple[int, int, list[tuple[int, int]], int] | None:
    cells = list(rows[row_index])
    labels = [normalized_label(value) for value in cells]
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
        subheaders = [normalized_label(value) for value in rows[subheader_index]]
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


def parse_visual_routine_rows(
    rows: list[tuple],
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
        normalized_values = [normalized_label(value) for value in values]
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
            label = normalized_label(value)
            if label.startswith("entrada en calor"):
                raw = value.strip()
                after_label = raw.split(":", maxsplit=1)
                active_warmup = (
                    after_label[1].strip()
                    if len(after_label) == 2 and after_label[1].strip()
                    else None
                )

        visual_header = _visual_header(rows, row_index)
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
        if _blank(exercise):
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
    parsed, parse_errors = parse_structured_routine_rows(normalized_rows, max_set_count)
    return parsed, errors + parse_errors
