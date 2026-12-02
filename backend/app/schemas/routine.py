from typing import Optional

from pydantic import BaseModel


class RoutineExerciseResponse(BaseModel):
    id: str
    day: str
    sort_order: int
    exercise_name: str
    sets: int
    repetitions: int
    weight_kg: float
    rir_rpe: Optional[float] = None
    rest_seconds: Optional[int] = None
    notes: Optional[str] = None


class RoutineVersionResponse(BaseModel):
    id: str
    athlete_id: str
    version_number: int
    is_active: bool
    exercises: list[RoutineExerciseResponse]


class RoutineImportResponse(BaseModel):
    version_number: int
    imported_rows: int


class RoutineValidationError(BaseModel):
    row: int
    field: str
    message: str
