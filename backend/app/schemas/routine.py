from uuid import UUID
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RoutineSetResponse(BaseModel):
    set_number: int
    weight_kg: float
    repetitions: int
    rir_rpe: Optional[float] = None


class RoutineSetUpdateRequest(BaseModel):
    set_number: int = Field(ge=1)
    weight_kg: float = Field(ge=0, allow_inf_nan=False)
    repetitions: int = Field(ge=1)
    rir_rpe: Optional[float] = Field(None, allow_inf_nan=False)

    model_config = ConfigDict(extra="forbid")


class RoutineExerciseUpdateRequest(BaseModel):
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


class AthleteExerciseSetsUpdateRequest(BaseModel):
    exercise_id: UUID
    set_details: list[RoutineSetUpdateRequest] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_set_order(self):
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


class RoutineSaveResponse(BaseModel):
    version_number: int
    updated_rows: int


class RoutineValidationError(BaseModel):
    row: int
    field: str
    message: str
