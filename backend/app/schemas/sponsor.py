from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class SponsorResponse(BaseModel):
    id: str
    name: str
    tagline: Optional[str] = None
    image_url: str
    target_url: str
    is_active: bool
    click_count: int
    created_at: datetime
