from fastapi import APIRouter, Depends, File, Query, UploadFile
from app.core.security import get_current_user, require_admin_user
from app.services.user_service import UserService, get_user_service
from app.schemas.user import (
    UserProfileResponse,
    UserPasswordUpdateRequest,
    UserProfileUpdateRequest,
    UserRoleUpdateRequest,
)
from app.schemas.auth import MessageResponse
from app.utils.file_utils import MAX_IMAGE_SIZE_BYTES

router = APIRouter()


@router.put("/me/password", response_model=MessageResponse)
async def update_my_password(
    payload: UserPasswordUpdateRequest,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    await service.update_password(current_user.id, payload)
    return MessageResponse(message="Contraseña actualizada correctamente.")


@router.get("/admin", response_model=list[UserProfileResponse])
async def list_users(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_admin: UserProfileResponse = Depends(require_admin_user),
    service: UserService = Depends(get_user_service),
):
    return await service.list_users(limit=limit, offset=offset)


@router.patch("/admin/{user_id}/role", response_model=UserProfileResponse)
async def update_user_role(
    user_id: str,
    payload: UserRoleUpdateRequest,
    current_admin: UserProfileResponse = Depends(require_admin_user),
    service: UserService = Depends(get_user_service),
):
    return await service.update_user_role(current_admin, user_id, payload.role)


@router.get("/me", response_model=UserProfileResponse)
async def get_my_profile(
    current_user: UserProfileResponse = Depends(get_current_user),
):
    """Retorna el perfil del usuario actualmente autenticado."""
    return current_user


@router.put("/me", response_model=UserProfileResponse)
async def update_my_profile(
    payload: UserProfileUpdateRequest,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    """
    Actualiza first_name y last_name del usuario.
    El campo email es estrictamente inmutable.
    """
    return await service.update_profile(current_user.id, payload)


@router.post("/me/avatar", response_model=UserProfileResponse)
async def upload_my_avatar(
    file: UploadFile = File(...),
    current_user: UserProfileResponse = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    """
    Sube un archivo de imagen (JPG, PNG, WebP) al bucket de Supabase Storage
    y actualiza la URL pública en public.profiles.
    """
    contents = await file.read(MAX_IMAGE_SIZE_BYTES + 1)
    return await service.upload_avatar(
        user_id=current_user.id,
        file_bytes=contents,
        filename=file.filename,
        content_type=file.content_type,
    )