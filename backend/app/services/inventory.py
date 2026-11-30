"""Shared PostgreSQL inventory reads and lazy expiration operations."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking
from app.models.event import Event
from app.models.hold import Hold


@dataclass(frozen=True)
class InventorySnapshot:
    capacity: int
    active_holds: int
    confirmed_bookings: int
    available: int


async def database_time(session: AsyncSession) -> datetime:
    """Read current database wall time after required serialization locks are held."""
    return (await session.execute(select(func.clock_timestamp()))).scalar_one()


async def expire_event_holds(
    session: AsyncSession, event_id: UUID, now: datetime
) -> int:
    """Lazy expire a single event's stale holds inside its inventory transaction."""
    result = await session.execute(
        update(Hold)
        .where(
            Hold.event_id == event_id,
            Hold.status == "ACTIVE",
            Hold.expires_at <= now,
        )
        .values(status="EXPIRED", updated_at=now)
    )
    return result.rowcount or 0


async def inventory_snapshot(
    session: AsyncSession, event: Event, now: datetime
) -> InventorySnapshot:
    """Calculate authoritative availability using the single shared formula."""
    active_result = await session.execute(
        select(func.coalesce(func.sum(Hold.quantity), 0)).where(
            Hold.event_id == event.id,
            Hold.status == "ACTIVE",
            Hold.expires_at > now,
        )
    )
    confirmed_result = await session.execute(
        select(func.coalesce(func.sum(Booking.quantity), 0)).where(
            Booking.event_id == event.id,
            Booking.status == "CONFIRMED",
        )
    )
    active_holds = int(active_result.scalar_one())
    confirmed_bookings = int(confirmed_result.scalar_one())
    return InventorySnapshot(
        capacity=event.capacity,
        active_holds=active_holds,
        confirmed_bookings=confirmed_bookings,
        available=event.capacity - active_holds - confirmed_bookings,
    )
