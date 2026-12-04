from typing import Optional

from pydantic import BaseModel, Field


class RoutineSetResponse(BaseModel):
    set_number: int
    weight_kg: float
    repetitions: int
    rir_rpe: Optional[float] = None


class RoutineExerciseResponse(BaseModel):
    id: str
    week_number: int = 1
    day_number: int = 1
    day: str
    sort_order: int
    exercise_name: str
    sets: int
    repetitions: int
    weight_kg: float
    rir_rpe: Optional[float] = None
    rest_seconds: Optional[int] = None
    notes: Optional[str] = None
    warmup_notes: Optional[str] = None
    set_details: list[RoutineSetResponse] = Field(default_factory=list)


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
