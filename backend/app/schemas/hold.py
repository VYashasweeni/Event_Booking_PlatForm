from uuid import UUID
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict, model_validator


class HoldCreate(BaseModel):
    quantity: int | None = Field(default=None, gt=0)
    seat_numbers: list[str] | None = Field(default=None, min_length=1, max_length=10)
    ttl_seconds: Optional[int] = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_selection(self):
        if self.quantity is None and self.seat_numbers is None:
            raise ValueError("Select at least one seat.")
        if self.seat_numbers is not None:
            if len(set(self.seat_numbers)) != len(self.seat_numbers):
                raise ValueError("A seat cannot be selected more than once.")
            if self.quantity is not None and self.quantity != len(self.seat_numbers):
                raise ValueError("Quantity must match the selected seats.")
        return self


class HoldOut(BaseModel):
    id: UUID
    event_id: UUID
    event_title: str | None = None
    user_id: UUID
    quantity: int
    seat_numbers: list[str] = Field(default_factory=list)
    status: str
    expires_at: datetime
    confirmed_at: datetime | None = None
    cancelled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
