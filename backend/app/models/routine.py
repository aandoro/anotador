from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class RoutineExerciseModel(BaseModel):
    id: str
    routine_version_id: str
    day: str
    sort_order: int
    exercise_name: str
    sets: int
    repetitions: int
    weight_kg: float
    rir_rpe: Optional[float] = None
    rest_seconds: Optional[int] = None
    notes: Optional[str] = None


class RoutineVersionModel(BaseModel):
    id: str
    athlete_id: str
    version_number: int
    is_active: bool
    created_by: str
    created_at: Optional[datetime] = None
    exercises: list[RoutineExerciseModel] = Field(default_factory=list)
