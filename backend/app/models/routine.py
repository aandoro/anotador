from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, model_validator


class RoutineSetModel(BaseModel):
    set_number: int
    weight_kg: Optional[float] = None
    repetitions: int | str
    rir_rpe: Optional[float] = None
    target_weight_kg: Optional[float] = None
    target_repetitions: Optional[int | str] = None
    target_rir_rpe: Optional[float] = None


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
    weight_kg: Optional[float] = None
    rir_rpe: Optional[float] = None
    rest_seconds: Optional[int] = None
    notes: Optional[str] = None
    warmup_notes: Optional[str] = None
    completed_at: Optional[datetime] = None
    lineage_id: Optional[str] = None
    position: int = 0
    is_completed: bool = False
    set_details: list[RoutineSetModel] = Field(default_factory=list)

    @model_validator(mode="after")
    def sync_is_completed(self):
        self.is_completed = self.completed_at is not None
        return self


class RoutineVersionModel(BaseModel):
    id: str
    athlete_id: str
    version_number: int
    is_active: bool
    created_by: str
    created_at: Optional[datetime] = None
    exercises: list[RoutineExerciseModel] = Field(default_factory=list)
