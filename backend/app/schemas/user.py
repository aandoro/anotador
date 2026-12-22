from typing import Literal, Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.utils.password_validation import validate_strong_password


class UserProfileResponse(BaseModel):
    id: str
    email: str
    first_name: str
    last_name: str
    role: Literal["admin", "coach", "athlete"]
    coach_code: Optional[str] = None
    email_verified: bool = False
    profile_image_url: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class UserProfileUpdateRequest(BaseModel):
    """
    Esquema para actualización de perfil.
    REGLA ESTRICTA: El campo 'email' NO es aceptado ni editable.
    extra='forbid' rechaza cualquier intento de enviar 'email' con error 422.
    """
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)

    @field_validator("first_name", "last_name")
    @classmethod
    def validate_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("El campo no puede estar vacío.")
        return trimmed

    model_config = ConfigDict(extra="forbid")


class UserRoleUpdateRequest(BaseModel):
    role: Literal["admin", "coach", "athlete"]

    model_config = ConfigDict(extra="forbid")


class UserPasswordUpdateRequest(BaseModel):
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        return validate_strong_password(value)

    model_config = ConfigDict(extra="forbid")