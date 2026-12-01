from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.schemas.sponsor import SponsorResponse
from app.services.sponsor_service import SponsorService, get_sponsor_service

router = APIRouter()


@router.get(
    "/active",
    response_model=Optional[SponsorResponse],
    status_code=status.HTTP_200_OK,
)
async def get_active_sponsor(
    service: SponsorService = Depends(get_sponsor_service),
) -> Optional[SponsorResponse]:
    return await service.get_active()


@router.post(
    "/{sponsor_id}/click",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def register_sponsor_click(
    sponsor_id: UUID,
    service: SponsorService = Depends(get_sponsor_service),
) -> Response:
    await service.register_click(sponsor_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
