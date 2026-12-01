from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class SponsorModel(BaseModel):
    id: str
    name: str
    tagline: Optional[str] = None
    image_url: str
    target_url: str
    is_active: bool = True
    click_count: int = 0
    created_at: datetime
