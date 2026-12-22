from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.personal_record import PersonalRecordResponse
from app.schemas.routine import RoutineVersionResponse


class AthleteSummary(BaseModel):
    id: str
    first_name: str
    last_name: str
    profile_image_url: Optional[str] = None
    relationship_id: Optional[str] = None
    unlink_pending: bool = False


class RelationshipResponse(BaseModel):
    id: str
    trainer_id: str
    athlete_id: str
    status: str
    created_at: datetime
    ended_at: Optional[datetime] = None
    unlink_pending: bool = False


class TokenRequest(BaseModel):
    token: str = Field(..., min_length=32, max_length=256)


class CoachCodeRequest(BaseModel):
    coach_code: str = Field(..., min_length=1, max_length=32)


class UnlinkRequestResponse(BaseModel):
    message: str
    unlink_pending: bool = True


class AthleteDetailResponse(BaseModel):
    athlete: AthleteSummary
    records: List[PersonalRecordResponse]
    routine: Optional[RoutineVersionResponse] = None
