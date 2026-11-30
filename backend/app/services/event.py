from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.event import EventRepository
from app.models.hold import Hold
from app.models.booking import Booking
from app.schemas.event import EventCreate, EventUpdate, EventOut
from app.services.inventory import database_time, expire_event_holds, inventory_snapshot


async def list_events(session, limit: int = 100, offset: int = 0):
    repo = EventRepository(session)
    events = await repo.list_published(limit=limit, offset=offset)
    return [await _event_with_availability(session, e) for e in events]


async def get_event(session, event_id) -> EventOut:
    repo = EventRepository(session)
    event = await repo.get_by_id(event_id)
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return await _event_with_availability(session, event)


async def create_event(session, payload: EventCreate, organizer_id: UUID) -> EventOut:
    repo = EventRepository(session)
    event = await repo.create(
        title=payload.title,
        description=payload.description,
        capacity=payload.capacity,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        status="PUBLISHED",
        organizer_id=organizer_id,
    )
    await session.commit()
    return await _event_with_availability(session, event)


async def update_event(session, event_id, organizer_id: UUID, payload: EventUpdate) -> EventOut:
    repo = EventRepository(session)
    event = await repo.get_for_update(event_id)  # lock the event row
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    if event.organizer_id != organizer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to modify this event",
        )

    update_data = payload.model_dump(exclude_unset=True)
    now = await database_time(session)
    update_data["updated_at"] = now

    # Status updates share the event lock with all inventory mutations. Expire
    # already-due holds before changing event state so stale allocations do not
    # survive a cancellation/archive operation.
    await expire_event_holds(session, event.id, now)

    # If capacity is being reduced, verify it won't violate the inventory invariant
    if "capacity" in update_data and update_data["capacity"] < event.capacity:
        inventory = await inventory_snapshot(session, event, now)
        allocated = inventory.active_holds + inventory.confirmed_bookings
        if update_data["capacity"] < allocated:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot reduce capacity to {update_data['capacity']}: "
                       f"{allocated} seats are already allocated (active holds + confirmed bookings)",
            )

    event = await repo.update(event, **update_data)
    await session.commit()
    await session.refresh(event)
    return await _event_with_availability(session, event)


async def delete_event(session, event_id, organizer_id: UUID):
    repo = EventRepository(session)
    event = await repo.get_for_update(event_id)  # lock the event row
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    if event.organizer_id != organizer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this event",
        )
    hold_count = await session.scalar(
        select(func.count()).select_from(Hold).where(Hold.event_id == event.id)
    )
    booking_count = await session.scalar(
        select(func.count()).select_from(Booking).where(Booking.event_id == event.id)
    )
    if (hold_count or 0) + (booking_count or 0) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EVENT_HAS_RESERVATIONS", "message": "An event with reservation history cannot be deleted."},
        )
    await repo.delete(event)
    await session.commit()


async def _event_with_availability(session, event) -> EventOut:
    now = await database_time(session)
    inventory = await inventory_snapshot(session, event, now)
    return EventOut(
        id=event.id,
        organizer_id=event.organizer_id,
        title=event.title,
        description=event.description,
        capacity=event.capacity,
        starts_at=event.starts_at,
        ends_at=event.ends_at,
        status=event.status,
        available=inventory.available,
        created_at=event.created_at,
        updated_at=event.updated_at,
    )
