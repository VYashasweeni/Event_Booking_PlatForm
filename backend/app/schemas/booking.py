from uuid import UUID
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class BookingOut(BaseModel):
    id: UUID
    hold_id: UUID
    user_id: UUID
    event_id: UUID
    event_title: str | None = None
    event_starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    quantity: int
    seat_numbers: list[str] = Field(default_factory=list)
    status: str
    confirmed_at: datetime
    cancelled_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
