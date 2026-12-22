from typing import List, Optional
from fastapi import APIRouter, Depends, File, Response, UploadFile

from app.core.security import get_current_user, require_admin_user, require_verified_user
from app.schemas.auth import MessageResponse
from app.schemas.trainer import (
    AthleteDetailResponse,
    AthleteSummary,
    CoachCodeRequest,
    RelationshipResponse,
    TokenRequest,
    UnlinkRequestResponse,
)
from app.schemas.routine import (
    AthleteRoutineSetsUpdateRequest,
    RoutineImportResponse,
    RoutineSaveResponse,
    RoutineUpdateRequest,
    RoutineVersionResponse,
)
from app.schemas.user import UserProfileResponse
from app.services.trainer_service import TrainerService, get_trainer_service
from app.services.routine_service import RoutineService, get_routine_service

router = APIRouter()


@router.post("/link", response_model=RelationshipResponse)
async def link_coach_by_code(
    payload: CoachCodeRequest,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.link_by_code(current_user, payload.coach_code)


@router.get("/routine/active", response_model=Optional[RoutineVersionResponse])
async def get_active_routine(
    current_user: UserProfileResponse = Depends(get_current_user),
    service: RoutineService = Depends(get_routine_service),
):
    return await service.active_for_athlete(current_user)


@router.put("/routine/active/sets", response_model=RoutineSaveResponse)
async def update_active_routine_sets(
    payload: AthleteRoutineSetsUpdateRequest,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: RoutineService = Depends(get_routine_service),
):
    return await service.update_active_sets(current_user, payload)


@router.get("/athletes/{athlete_id}/routine/export")
async def export_routine(
    athlete_id: str,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: RoutineService = Depends(get_routine_service),
):
    content, filename = await service.export(current_user, athlete_id)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/athletes/{athlete_id}/routine/import",
    response_model=RoutineImportResponse,
)
async def import_routine(
    athlete_id: str,
    file: UploadFile = File(...),
    current_user: UserProfileResponse = Depends(get_current_user),
    service: RoutineService = Depends(get_routine_service),
):
    return await service.import_file(current_user, athlete_id, file)


@router.put("/athletes/{athlete_id}/routine", response_model=RoutineSaveResponse)
async def update_routine(
    athlete_id: str,
    payload: RoutineUpdateRequest,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: RoutineService = Depends(get_routine_service),
):
    return await service.update_active(current_user, athlete_id, payload)


@router.get("/athletes", response_model=List[AthleteSummary])
async def list_athletes(
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.list_athletes(current_user)


@router.get("/athletes/{athlete_id}", response_model=AthleteDetailResponse)
async def get_athlete(
    athlete_id: str,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.get_athlete_detail(current_user, athlete_id)


@router.post(
    "/relationships/{relationship_id}/unlink",
    response_model=UnlinkRequestResponse,
)
async def request_unlink(
    relationship_id: str,
    current_user: UserProfileResponse = Depends(get_current_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.request_unlink(current_user, relationship_id)


@router.post("/unlink/confirm", response_model=MessageResponse)
async def confirm_unlink(
    payload: TokenRequest,
    current_user: UserProfileResponse = Depends(require_verified_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.confirm_unlink(current_user, payload.token)


@router.post(
    "/admin/relationships/{relationship_id}/end",
    response_model=MessageResponse,
)
async def admin_end_relationship(
    relationship_id: str,
    current_user: UserProfileResponse = Depends(require_admin_user),
    service: TrainerService = Depends(get_trainer_service),
):
    return await service.admin_unlink(current_user, relationship_id)
