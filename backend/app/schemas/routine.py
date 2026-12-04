from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.utils.routine_parsing import parse_athlete_repetitions, parse_coach_repetitions


class RoutineSetResponse(BaseModel):
    set_number: int
    weight_kg: Optional[float] = None
    repetitions: int | str
    rir_rpe: Optional[float] = None
    target_weight_kg: Optional[float] = None
    target_repetitions: Optional[int | str] = None
    target_rir_rpe: Optional[float] = None


class RoutineSetUpdateRequest(BaseModel):
    set_number: int = Field(ge=1)
    weight_kg: Optional[float] = Field(None, ge=0, allow_inf_nan=False)
    repetitions: int | str
    rir_rpe: Optional[float] = Field(None, ge=1, le=10, allow_inf_nan=False)
    target_weight_kg: Optional[float] = Field(None, ge=0, allow_inf_nan=False)
    target_repetitions: Optional[int | str] = None
    target_rir_rpe: Optional[float] = Field(None, ge=1, le=10, allow_inf_nan=False)

    @field_validator("repetitions", mode="before")
    @classmethod
    def validate_repetitions(cls, value: Any) -> int | str:
        return parse_coach_repetitions(value)[0]

    @field_validator("target_repetitions", mode="before")
    @classmethod
    def validate_target_repetitions(cls, value: Any) -> Optional[int | str]:
        if value is None:
            return None
        return parse_coach_repetitions(value)[0]

    model_config = ConfigDict(extra="forbid")


class RoutineExerciseUpdateRequest(BaseModel):
    id: Optional[UUID] = None
    week_number: int = Field(ge=1)
    day_number: int = Field(ge=1)
    day: str = Field(min_length=1, max_length=120)
    warmup_notes: Optional[str] = Field(None, max_length=1000)
    sort_order: int = Field(ge=1)
    exercise_name: str = Field(min_length=1, max_length=200)
    rest_seconds: Optional[int] = Field(None, ge=0)
    notes: Optional[str] = Field(None, max_length=1000)
    set_details: list[RoutineSetUpdateRequest] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_set_order(self):
        numbers = [item.set_number for item in self.set_details]
        if numbers != list(range(1, len(numbers) + 1)):
            raise ValueError("Las series deben estar numeradas de forma consecutiva.")
        return self

    model_config = ConfigDict(extra="forbid")


class RoutineUpdateRequest(BaseModel):
    expected_version_id: UUID
    exercises: list[RoutineExerciseUpdateRequest] = Field(min_length=1, max_length=500)

    model_config = ConfigDict(extra="forbid")


class AthleteRoutineSetUpdateRequest(BaseModel):
    set_number: int = Field(ge=1)
    weight_kg: float = Field(ge=0, allow_inf_nan=False)
    repetitions: int
    rir_rpe: float = Field(ge=1, le=10, allow_inf_nan=False)

    @field_validator("repetitions", mode="before")
    @classmethod
    def validate_repetitions(cls, value: Any) -> int:
        return parse_athlete_repetitions(value)

    model_config = ConfigDict(extra="forbid")


class AthleteExerciseSetsUpdateRequest(BaseModel):
    exercise_id: UUID
    set_details: Optional[list[AthleteRoutineSetUpdateRequest]] = Field(
        None, min_length=1, max_length=100
    )
    completed: Optional[bool] = None

    @model_validator(mode="after")
    def validate_payload(self):
        if self.set_details is None and self.completed is None:
            raise ValueError("Debe enviar series o un cambio de estado de completado.")
        if self.set_details is not None:
            numbers = [item.set_number for item in self.set_details]
            if numbers != list(range(1, len(numbers) + 1)):
                raise ValueError("Las series deben estar numeradas de forma consecutiva.")
        return self

    model_config = ConfigDict(extra="forbid")


class AthleteRoutineSetsUpdateRequest(BaseModel):
    expected_version_id: UUID
    exercises: list[AthleteExerciseSetsUpdateRequest] = Field(min_length=1, max_length=500)

    model_config = ConfigDict(extra="forbid")


class RoutineExerciseResponse(BaseModel):
    id: str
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
    is_completed: bool = False
    lineage_id: Optional[str] = None
    position: int = 0
    set_details: list[RoutineSetResponse] = Field(default_factory=list)

    @model_validator(mode="after")
    def sync_is_completed(self):
        self.is_completed = self.completed_at is not None
        return self


class RoutineVersionResponse(BaseModel):
    id: str
    athlete_id: str
    version_number: int
    is_active: bool
    exercises: list[RoutineExerciseResponse]


class RoutineImportResponse(BaseModel):
    version_number: int
    imported_rows: int


class RoutineSaveResponse(BaseModel):
    version_number: int
    updated_rows: int
    recorded_prs: int = 0


class RoutineValidationError(BaseModel):
    row: int
    field: str
    message: str
