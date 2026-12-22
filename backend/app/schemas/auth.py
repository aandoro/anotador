from typing import Optional
from pydantic import BaseModel, EmailStr, Field, field_validator
from app.schemas.user import UserProfileResponse
from app.utils.password_validation import validate_strong_password


class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Contraseña segura (8-128 caracteres, mayúscula, minúscula, número y signo)",
    )
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        return validate_strong_password(value)

    @field_validator("first_name", "last_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("El campo no puede estar vacío.")
        return trimmed

    model_config = {"extra": "forbid"}


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=1, description="Refresh token para renovar la sesión")

    @field_validator("refresh_token")
    @classmethod
    def clean_refresh_token(cls, v: str) -> str:
        trimmed = v.strip()
        if not trimmed:
            raise ValueError("El refresh token no puede estar vacío.")
        return trimmed


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=1, description="Token o código de verificación")
    new_password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Nueva contraseña segura (8-128 caracteres, mayúscula, minúscula, número y signo)",
    )

    @field_validator("token")
    @classmethod
    def clean_token(cls, v: str) -> str:
        return v.strip()

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        return validate_strong_password(value)


class MessageResponse(BaseModel):
    message: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: Optional[int] = None
    refresh_token: Optional[str] = None
    user: UserProfileResponse


class RegistrationResponse(BaseModel):
    access_token: Optional[str] = None
    token_type: str = "bearer"
    expires_in: Optional[int] = None
    refresh_token: Optional[str] = None
    user: Optional[UserProfileResponse] = None
    message: Optional[str] = None