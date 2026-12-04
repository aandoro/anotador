import math
import re
from datetime import date, datetime
from typing import Any

_COACH_REPS_PATTERN = re.compile(r"^\s*([0-9]+)\s*(?:-\s*([0-9]+)\s*)?$")
_ATHLETE_REPS_PATTERN = re.compile(r"^\s*([0-9]+)\s*$")


def parse_coach_repetitions(raw: Any) -> tuple[int | str, int]:
    """
    Valida y normaliza la prescripción de repeticiones del coach.
    Retorna `(valor_guardado, minimo_entero)` donde `valor_guardado` es `int`
    para valores únicos o `"A-B"` para rangos crecientes.
    """
    if isinstance(raw, bool) or raw is None:
        raise ValueError(
            "Las repeticiones deben ser un entero positivo o un rango (ej. 8-10)."
        )
    if isinstance(raw, (datetime, date)):
        raise ValueError(
            "Excel interpretó el rango de repeticiones como fecha; formatea la celda "
            "como Texto antes de escribir (ej. 8-10)."
        )
    if isinstance(raw, int):
        if raw < 1:
            raise ValueError("Las repeticiones deben ser mayores o iguales a 1.")
        return raw, raw
    if isinstance(raw, float):
        if not math.isfinite(raw) or int(raw) != raw or raw < 1:
            raise ValueError(
                "Las repeticiones deben ser un entero positivo o un rango (ej. 8-10)."
            )
        value = int(raw)
        return value, value
    if isinstance(raw, str):
        match = _COACH_REPS_PATTERN.fullmatch(raw)
        if not match:
            raise ValueError(
                "Las repeticiones deben ser un entero positivo o un rango (ej. 8-10)."
            )
        first = int(match.group(1))
        second_raw = match.group(2)
        if second_raw is None:
            if first < 1:
                raise ValueError("Las repeticiones deben ser mayores o iguales a 1.")
            return first, first
        second = int(second_raw)
        if first < 1 or second < 1:
            raise ValueError("Las repeticiones deben ser mayores o iguales a 1.")
        if first > second:
            raise ValueError(
                "El rango de repeticiones debe ir de menor a mayor (ej. 8-10)."
            )
        if first == second:
            return first, first
        return f"{first}-{second}", first
    raise ValueError(
        "Las repeticiones deben ser un entero positivo o un rango (ej. 8-10)."
    )


def parse_athlete_repetitions(raw: Any) -> int:
    """
    Valida la ejecución real del atleta: únicamente un entero positivo >= 1
    (sin rangos, decimales ni booleanos).
    """
    if isinstance(raw, bool) or raw is None:
        raise ValueError("Las repeticiones deben ser un entero positivo único.")
    if isinstance(raw, int):
        if raw < 1:
            raise ValueError("Las repeticiones deben ser mayores o iguales a 1.")
        return raw
    if isinstance(raw, float):
        if not math.isfinite(raw) or int(raw) != raw or raw < 1:
            raise ValueError("Las repeticiones deben ser un entero positivo único.")
        return int(raw)
    if isinstance(raw, str):
        match = _ATHLETE_REPS_PATTERN.fullmatch(raw)
        if not match:
            raise ValueError(
                "Las repeticiones deben ser un entero positivo único (no un rango)."
            )
        value = int(match.group(1))
        if value < 1:
            raise ValueError("Las repeticiones deben ser mayores o iguales a 1.")
        return value
    raise ValueError("Las repeticiones deben ser un entero positivo único.")


def format_pr_notes(exercise: dict[str, Any], rpe: float | None) -> str:
    """Genera una nota trazable del origen en rutina para el PR automático."""
    week_number = exercise.get("week_number") or 1
    day_number = exercise.get("day_number") or 1
    day_name = (exercise.get("day") or "").strip()
    day_part = f"Día {day_number} ({day_name})" if day_name else f"Día {day_number}"
    parts = ["Rutina", f"Semana {week_number}", day_part]
    if rpe is not None:
        rpe_float = float(rpe)
        rpe_text = str(int(rpe_float)) if rpe_float.is_integer() else str(rpe_float)
        parts.append(f"RPE {rpe_text}")
    return " · ".join(parts)[:500]


def sanitize_pr_exercise_name(name: str) -> str | None:
    """Normaliza el nombre del ejercicio para personal_records (2..150 chars)."""
    if not isinstance(name, str):
        return None
    cleaned = name.strip()
    if len(cleaned) < 2:
        return None
    return cleaned[:150]
