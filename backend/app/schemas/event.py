from uuid import UUID
from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, ConfigDict


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: Optional[str] = None
    capacity: int = Field(gt=0, le=2_147_483_647)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None


class EventUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = None
    capacity: Optional[int] = Field(default=None, gt=0, le=2_147_483_647)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    status: Optional[Literal["DRAFT", "PUBLISHED", "CANCELLED", "ARCHIVED"]] = None


class EventOut(BaseModel):
    id: UUID
    organizer_id: UUID
    title: str
    description: Optional[str]
    capacity: int
    starts_at: Optional[datetime]
    ends_at: Optional[datetime]
    status: str
    available: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AvailabilityOut(BaseModel):
    event_id: UUID
    capacity: int
    active_holds: int
    confirmed_bookings: int
    available: int
    occupied_seats: list[str] = Field(default_factory=list)
