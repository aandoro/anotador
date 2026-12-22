import asyncio
import logging
from fastapi import HTTPException, status
from app.core.config import settings
from app.repositories.auth_repository import AuthRepository, get_auth_repository
from app.repositories.user_repository import UserRepository, get_user_repository
from app.schemas.auth import (
    UserRegisterRequest,
    UserLoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    RegistrationResponse,
    MessageResponse,
)
from app.schemas.user import UserProfileResponse
from app.utils.auth_profile import profile_fields_from_auth_metadata

logger = logging.getLogger(__name__)

REGISTRATION_PENDING_MESSAGE = (
    "Si el correo no estaba registrado, enviamos un enlace de confirmación a tu casilla. "
    "Si ya tenías una cuenta, iniciá sesión o recuperá tu contraseña."
)

_DUPLICATE_SIGNUP_MARKERS = (
    "already registered",
    "already exists",
    "user_already_exists",
    "duplicate",
)
_DUPLICATE_SIGNUP_CODES = {"user_already_exists", "email_exists", "23505"}


def _is_duplicate_signup_error(exc: Exception) -> bool:
    code = str(getattr(exc, "code", "") or "").lower()
    if code in _DUPLICATE_SIGNUP_CODES:
        return True
    err_str = str(exc).lower()
    return any(marker in err_str for marker in _DUPLICATE_SIGNUP_MARKERS)


class AuthService:
    """
    Capa de servicio que orquesta la lógica de negocio para autenticación
    y recuperación de contraseña.
    """

    def __init__(
        self,
        auth_repo: AuthRepository = None,
        user_repo: UserRepository = None,
    ):
        self.auth_repo = auth_repo or get_auth_repository()
        self.user_repo = user_repo or get_user_repository()

    @staticmethod
    def _pending_registration_response() -> RegistrationResponse:
        return RegistrationResponse(
            access_token=None,
            token_type="bearer",
            expires_in=None,
            refresh_token=None,
            user=None,
            message=REGISTRATION_PENDING_MESSAGE,
        )

    async def register(self, payload: UserRegisterRequest) -> RegistrationResponse:
        """Registra un nuevo usuario en Auth y sincroniza su perfil en la base de datos."""
        try:
            auth_response = await asyncio.to_thread(
                self.auth_repo.sign_up,
                email=payload.email,
                password=payload.password,
                data={
                    "first_name": payload.first_name,
                    "last_name": payload.last_name,
                    "role": "athlete",
                },
            )
        except Exception as exc:
            if _is_duplicate_signup_error(exc):
                return self._pending_registration_response()
            logger.exception("Error al registrar usuario en Supabase Auth")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se pudo completar el registro. Verifica los datos e intenta nuevamente.",
            )

        user = getattr(auth_response, "user", None)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se pudo crear el usuario.",
            )

        session = getattr(auth_response, "session", None)
        access_token = session.access_token if session else None
        refresh_token = getattr(session, "refresh_token", None) if session else None
        expires_in = getattr(session, "expires_in", None) if session else None

        if session is None:
            identities = getattr(user, "identities", None)
            if identities is not None and len(identities) == 0:
                return self._pending_registration_response()

        # Sincronización o recuperación de perfil
        profile = await asyncio.to_thread(self.user_repo.get_profile_by_id, user.id)
        if not profile:
            fallback_data = {
                "id": user.id,
                "email": payload.email,
                "first_name": payload.first_name,
                "last_name": payload.last_name,
                "role": "athlete",
                "profile_image_url": None,
            }
            profile = await asyncio.to_thread(self.user_repo.upsert_profile, fallback_data)

        if not access_token:
            return self._pending_registration_response()

        return RegistrationResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=expires_in,
            refresh_token=refresh_token,
            user=UserProfileResponse(**profile.model_dump()),
            message=None,
        )

    async def login(self, payload: UserLoginRequest) -> TokenResponse:
        """Autentica al usuario en Supabase Auth y retorna los tokens de sesión."""
        try:
            auth_response = await asyncio.to_thread(
                self.auth_repo.sign_in_with_password,
                email=payload.email,
                password=payload.password,
            )
        except Exception as exc:
            logger.warning("Fallo al autenticar usuario en Supabase Auth: %s", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Credenciales incorrectas o usuario no encontrado",
            )

        session = getattr(auth_response, "session", None)
        user = getattr(auth_response, "user", None)

        if not session or not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Credenciales inválidas",
            )

        profile = await asyncio.to_thread(self.user_repo.get_profile_by_id, user.id)
        if not profile:
            meta = getattr(user, "user_metadata", {}) or {}
            metadata_fields = profile_fields_from_auth_metadata(meta)
            fallback_profile = {
                "id": user.id,
                "email": getattr(user, "email", payload.email),
                **metadata_fields,
                "first_name": metadata_fields["first_name"] or "Usuario",
                "role": "athlete",
            }
            profile = await asyncio.to_thread(self.user_repo.upsert_profile, fallback_profile)
        return TokenResponse(
            access_token=session.access_token,
            token_type="bearer",
            expires_in=getattr(session, "expires_in", None),
            refresh_token=getattr(session, "refresh_token", None),
            user=UserProfileResponse(**profile.model_dump()),
        )

    async def refresh_token(self, payload: RefreshTokenRequest) -> TokenResponse:
        """Renueva el access token a partir de un refresh token válido en Supabase Auth."""
        try:
            auth_response = await asyncio.to_thread(
                self.auth_repo.refresh_session,
                payload.refresh_token,
            )
        except Exception as exc:
            logger.warning("Fallo al refrescar sesión en Supabase Auth: %s", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token inválido o expirado",
            )

        session = getattr(auth_response, "session", None)
        user = getattr(auth_response, "user", None)

        if not session or not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No se pudo renovar la sesión con el token provisto",
            )

        profile = await asyncio.to_thread(self.user_repo.get_profile_by_id, user.id)
        if not profile:
            meta = getattr(user, "user_metadata", {}) or {}
            metadata_fields = profile_fields_from_auth_metadata(meta)
            fallback_profile = {
                "id": user.id,
                "email": getattr(user, "email", ""),
                **metadata_fields,
                "first_name": metadata_fields["first_name"] or "Usuario",
                "role": "athlete",
            }
            profile = await asyncio.to_thread(self.user_repo.upsert_profile, fallback_profile)
        return TokenResponse(
            access_token=session.access_token,
            token_type="bearer",
            expires_in=getattr(session, "expires_in", None),
            refresh_token=getattr(session, "refresh_token", None) or payload.refresh_token,
            user=UserProfileResponse(**profile.model_dump()),
        )

    async def forgot_password(self, email: str) -> MessageResponse:
        """
        Envía enlace de restablecimiento garantizando respuesta idéntica
        para mitigar enumeración de cuentas.
        """
        generic_msg = (
            "Si el correo está registrado, recibirás un enlace "
            "para restablecer tu contraseña."
        )
        try:
            if not settings.FRONTEND_RESET_PASSWORD_URL:
                raise RuntimeError("FRONTEND_RESET_PASSWORD_URL no está configurado")
            await asyncio.to_thread(
                self.auth_repo.reset_password_for_email,
                email,
                settings.FRONTEND_RESET_PASSWORD_URL,
            )
        except Exception:
            logger.exception("Could not request password recovery email from Supabase")

        return MessageResponse(message=generic_msg)

    async def reset_password(self, token: str, new_password: str) -> MessageResponse:
        """Verifica token y actualiza la contraseña del usuario."""
        try:
            await asyncio.to_thread(
                self.auth_repo.reset_password_with_otp,
                token,
                new_password,
            )
        except Exception:
            logger.exception("No se pudo restablecer la contraseña")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se pudo restablecer la contraseña. El enlace o código es inválido o ha expirado.",
            )

        return MessageResponse(message="Contraseña restablecida exitosamente.")


# Helper para inyección de dependencias en FastAPI
def get_auth_service() -> AuthService:
    return AuthService()
