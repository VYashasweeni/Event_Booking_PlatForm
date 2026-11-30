from fastapi import APIRouter, Depends, HTTPException, status, Query
from uuid import UUID

from app.schemas.event import EventCreate, EventUpdate, EventOut, AvailabilityOut
from app.services.event import (
    list_events, get_event, create_event, update_event, delete_event,
)
from app.services.reservation import get_availability
from app.api.deps import get_db, get_current_user
from app.db.session import AsyncSession

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=list[EventOut])
async def list_events_endpoint(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    return await list_events(db, limit=limit, offset=offset)


@router.get("/{event_id}", response_model=EventOut)
async def get_event_endpoint(event_id: UUID, db: AsyncSession = Depends(get_db)):
    return await get_event(db, event_id)


@router.get("/{event_id}/availability", response_model=AvailabilityOut)
async def availability_endpoint(event_id: UUID, db: AsyncSession = Depends(get_db)):
    return await get_availability(db, event_id)


@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
async def create_event_endpoint(
    payload: EventCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UUID = Depends(get_current_user),
):
    from app.models.user import User
    # Repo check for organizer role
    from app.repositories.user import UserRepository
    repo = UserRepository(db)
    user = await repo.get_by_id(current_user)
    if not user or user.role not in ("ORGANIZER", "ADMIN"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organizer role required")
    return await create_event(db, payload, current_user)


@router.patch("/{event_id}", response_model=EventOut)
async def update_event_endpoint(
    event_id: UUID,
    payload: EventUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: UUID = Depends(get_current_user),
):
    return await update_event(db, event_id, current_user, payload)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event_endpoint(
    event_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UUID = Depends(get_current_user),
):
    await delete_event(db, event_id, current_user)
