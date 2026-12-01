import asyncio
from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status

from app.repositories.sponsor_repository import SponsorRepository, get_sponsor_repository
from app.schemas.sponsor import SponsorResponse


class SponsorService:
    def __init__(self, repository: Optional[SponsorRepository] = None):
        self.repository = repository or get_sponsor_repository()

    async def get_active(self) -> Optional[SponsorResponse]:
        sponsor = await asyncio.to_thread(self.repository.get_active)
        return SponsorResponse(**sponsor.model_dump()) if sponsor else None

    async def register_click(self, sponsor_id: UUID) -> None:
        updated = await asyncio.to_thread(self.repository.increment_click, sponsor_id)
        if not updated:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sponsor no encontrado",
            )


def get_sponsor_service() -> SponsorService:
    return SponsorService()
