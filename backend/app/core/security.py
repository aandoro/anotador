from typing import Dict, Any
import logging
import jwt
from jwt.exceptions import PyJWTError, ExpiredSignatureError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.core.config import settings
from app.core.supabase import supabase_admin_client, get_supabase_admin_client
from app.schemas.user import UserProfileResponse
from app.utils.auth_profile import profile_fields_from_auth_metadata

security = HTTPBearer()
logger = logging.getLogger(__name__)


def verify_supabase_jwt(token: str) -> Dict[str, Any]:
    """
    Decodifica y valida la firma del token JWT generado por Supabase Auth
    utilizando SUPABASE_JWT_SECRET con algoritmo HS256.
    """
    if not settings.SUPABASE_JWT_SECRET:
        logger.error("SUPABASE_JWT_SECRET no está configurado")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Configuración de autenticación del servidor incompleta",
        )

    expected_issuer = (
        f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1"
        if settings.SUPABASE_URL.strip()
        else None
    )
    if settings.ENVIRONMENT.strip().lower() == "production" and not expected_issuer:
        logger.error("SUPABASE_URL no está configurado en producción")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Configuración de autenticación del servidor incompleta",
        )

    decode_kwargs: Dict[str, Any] = {
        "algorithms": ["HS256"],
        "audience": "authenticated",
        "options": {"require": ["exp", "sub"]},
    }
    if expected_issuer is not None:
        decode_kwargs["issuer"] = expected_issuer

    try:
        payload = jwt.decode(
            token,
            settings.SUPABASE_JWT_SECRET,
            **decode_kwargs,
        )
        user_id = payload.get("sub")
        if not isinstance(user_id, str) or not user_id.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token inválido",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return payload
    except ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El token de acceso ha expirado",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except PyJWTError as e:
        logger.warning("Validación JWT fallida: %s", type(e).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> UserProfileResponse:
    """
    Dependencia FastAPI que extrae el token Bearer, decodifica el 'sub' (User UUID)
    y obtiene el perfil de la tabla public.profiles.
    """
    token = credentials.credentials
    payload = verify_supabase_jwt(token)
    user_id = payload.get("sub")

    from app.repositories.user_repository import get_user_repository

    user_repo = get_user_repository()
    profile = user_repo.get_profile_by_id(user_id)

    needs_auth_metadata = (
        profile is None
        or not profile.first_name.strip()
        or profile.first_name.strip().lower() == "usuario"
        or not profile.last_name.strip()
        or not profile.profile_image_url
    )
    if needs_auth_metadata:
        try:
            admin_client = supabase_admin_client or get_supabase_admin_client()
            auth_user_res = admin_client.auth.admin.get_user_by_id(user_id)
            user_obj = auth_user_res.user if hasattr(auth_user_res, "user") else auth_user_res
            meta = getattr(user_obj, "user_metadata", {}) or {}
            metadata_fields = profile_fields_from_auth_metadata(meta)
            if profile:
                profile_data = profile.model_dump()
                if (
                    not profile.first_name.strip()
                    or profile.first_name.strip().lower() == "usuario"
                ):
                    profile_data["first_name"] = (
                        metadata_fields["first_name"] or profile.first_name
                    )
                if not profile.last_name.strip():
                    profile_data["last_name"] = metadata_fields["last_name"]
                if not profile.profile_image_url:
                    profile_data["profile_image_url"] = metadata_fields["profile_image_url"]
            else:
                profile_data = {
                    "id": user_id,
                    "email": getattr(user_obj, "email", payload.get("email", "")),
                    **metadata_fields,
                    "first_name": metadata_fields["first_name"] or "Usuario",
                    "role": "athlete",
                }
            profile = user_repo.upsert_profile(profile_data)
        except Exception as exc:
            if profile is None:
                logger.exception("No se pudo crear el perfil de usuario")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Perfil de usuario no encontrado en la base de datos",
                ) from exc
            logger.warning("No se pudo completar el perfil desde metadata de Auth: %s", exc)

    verified = False
    try:
        from app.repositories.auth_repository import get_auth_repository

        auth_result = get_auth_repository().get_user_by_id(user_id)
        auth_user = auth_result.user if hasattr(auth_result, "user") else auth_result
        verified_email = getattr(auth_user, "email", None)
        verified = bool(
            verified_email
            and verified_email.lower() == profile.email.lower()
            and (
                getattr(auth_user, "email_confirmed_at", None)
                or getattr(auth_user, "confirmed_at", None)
            )
        )
    except Exception:
        logger.exception("No se pudo comprobar el estado de verificación del email")
        verified = False
    return UserProfileResponse(**profile.model_dump(), email_verified=verified)


def require_admin_user(
    current_user: UserProfileResponse = Depends(get_current_user),
) -> UserProfileResponse:
    """
    Dependencia de autorización que exige que el usuario tenga rol 'admin'.
    Si el usuario no es admin, lanza HTTP 403 Forbidden.
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren permisos de administrador para realizar esta acción",
        )
    return current_user


def require_records_user(
    current_user: UserProfileResponse = Depends(get_current_user),
) -> UserProfileResponse:
    """Keep the personal records/annotator API unavailable to coaches."""
    if current_user.role == "coach":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Los entrenadores no tienen acceso al Anotador personal",
        )
    return current_user