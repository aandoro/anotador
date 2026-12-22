import asyncio
from typing import Dict, Any, Optional
import logging
import jwt
from jwt.exceptions import PyJWTError, ExpiredSignatureError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.core.config import settings
from app.schemas.user import UserProfileResponse
from app.utils.auth_profile import (
    build_profile_data_from_auth,
    email_verified_from_jwt_payload,
    merge_profile_metadata,
    needs_profile_name_hydration,
)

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

    from app.repositories.auth_repository import get_auth_repository
    from app.repositories.user_repository import get_user_repository

    user_repo = get_user_repository()
    profile = await asyncio.to_thread(user_repo.get_profile_by_id, user_id)
    jwt_meta = (
        payload.get("user_metadata")
        if isinstance(payload.get("user_metadata"), dict)
        else {}
    )

    profile_data: Optional[Dict[str, Any]] = None
    should_upsert = False

    if profile is not None:
        profile_data, should_upsert = merge_profile_metadata(
            profile.model_dump(), jwt_meta
        )
        if needs_profile_name_hydration(profile_data):
            try:
                auth_user_res = await asyncio.to_thread(
                    get_auth_repository().get_user_by_id, user_id
                )
                user_obj = (
                    auth_user_res.user
                    if hasattr(auth_user_res, "user")
                    else auth_user_res
                )
                auth_meta = getattr(user_obj, "user_metadata", None)
                profile_data, auth_changed = merge_profile_metadata(
                    profile_data, auth_meta
                )
                should_upsert = should_upsert or auth_changed
            except Exception as exc:
                logger.warning(
                    "No se pudo completar el perfil desde metadata de Auth: %s",
                    type(exc).__name__,
                )
    else:
        try:
            auth_user_res = await asyncio.to_thread(
                get_auth_repository().get_user_by_id, user_id
            )
            user_obj = (
                auth_user_res.user
                if hasattr(auth_user_res, "user")
                else auth_user_res
            )
            auth_meta = getattr(user_obj, "user_metadata", None)
            profile_data = build_profile_data_from_auth(
                user_id=user_id,
                email=getattr(user_obj, "email", None) or payload.get("email", ""),
                metadata=auth_meta,
            )
            should_upsert = True
        except Exception as exc:
            logger.exception("No se pudo crear el perfil de usuario")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Perfil de usuario no encontrado en la base de datos",
            ) from exc

    if should_upsert and profile_data is not None:
        try:
            profile = await asyncio.to_thread(user_repo.upsert_profile, profile_data)
        except Exception as exc:
            if profile is None:
                logger.exception("No se pudo crear el perfil de usuario")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Perfil de usuario no encontrado en la base de datos",
                ) from exc
            logger.warning(
                "No se pudo persistir el perfil hidratado: %s", type(exc).__name__
            )

    verified = email_verified_from_jwt_payload(payload)
    return UserProfileResponse(**profile.model_dump(), email_verified=verified)


async def require_verified_user(
    current_user: UserProfileResponse = Depends(get_current_user),
) -> UserProfileResponse:
    """
    Dependencia de autorización que comprueba en Auth (fail-closed) que el
    correo del usuario esté verificado y coincida con el perfil actual.
    """
    from app.repositories.auth_repository import get_auth_repository

    try:
        auth_result = await asyncio.to_thread(
            get_auth_repository().get_user_by_id, current_user.id
        )
    except Exception as exc:
        logger.exception("No se pudo comprobar el estado de verificación del email")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo comprobar el estado de verificación del correo",
        ) from exc

    auth_user = auth_result.user if hasattr(auth_result, "user") else auth_result
    verified_email = getattr(auth_user, "email", None)
    is_verified = bool(
        isinstance(verified_email, str)
        and verified_email.strip()
        and verified_email.lower() == current_user.email.lower()
        and (
            getattr(auth_user, "email_confirmed_at", None)
            or getattr(auth_user, "confirmed_at", None)
        )
    )
    if not is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Debes verificar tu correo antes de confirmar",
        )
    return current_user.model_copy(update={"email_verified": True})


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