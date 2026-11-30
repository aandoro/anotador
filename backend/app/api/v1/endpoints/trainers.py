from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Query, status

from app.core.security import get_current_user
from app.schemas.trainer import (
    InvitationCreateRequest,
    InvitationCreateResponse,
    TokenRequest,
)
from app.schemas.user import UserProfileResponse
from app.services.trainer_service import TrainerService, get_trainer_service

router = APIRouter()


@router.get("/search", response_model=Dict[str, Any])
async def search_athlete(
    q: str = Query(..., min_length=3, max_length=100),
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.search(current_user, q)


@router.post(
    "/invitations",
    response_model=InvitationCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_invitation(
    payload: InvitationCreateRequest,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.invite(
        current_user,
        email=str(payload.email) if payload.email is not None else None,
        athlete_id=payload.athlete_id,
    )


@router.post("/invitations/accept")
async def accept_invitation(
    payload: TokenRequest,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.accept_invitation(current_user, payload.token)


@router.get("/athletes", response_model=List[Dict[str, Any]])
async def list_athletes(
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.list_athletes(current_user)


@router.get("/athletes/{athlete_id}")
async def get_athlete(
    athlete_id: str,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.get_athlete_detail(current_user, athlete_id)


@router.post("/relationships/{relationship_id}/unlink")
async def request_unlink(
    relationship_id: str,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.request_unlink(current_user, relationship_id)


@router.post("/unlink/confirm")
async def confirm_unlink(
    payload: TokenRequest,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.confirm_unlink(current_user, payload.token)


@router.post("/admin/relationships/{relationship_id}/end")
async def admin_end_relationship(
    relationship_id: str,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.admin_unlink(current_user, relationship_id)
