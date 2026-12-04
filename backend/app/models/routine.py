from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class RoutineSetModel(BaseModel):
    set_number: int
    weight_kg: float
    repetitions: int
    rir_rpe: Optional[float] = None


class RoutineExerciseModel(BaseModel):
    id: str
    routine_version_id: str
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
    set_details: list[RoutineSetModel] = Field(default_factory=list)


class RoutineVersionModel(BaseModel):
    id: str
    athlete_id: str
    version_number: int
    is_active: bool
    created_by: str
    created_at: Optional[datetime] = None
    exercises: list[RoutineExerciseModel] = Field(default_factory=list)
