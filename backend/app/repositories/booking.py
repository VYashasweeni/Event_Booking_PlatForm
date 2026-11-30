from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking


class BookingRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, booking_id) -> Booking | None:
        result = await self.session.execute(select(Booking).where(Booking.id == booking_id))
        return result.scalar_one_or_none()

    async def get_for_user(self, booking_id, user_id) -> Booking | None:
        result = await self.session.execute(
            select(Booking)
            .where(Booking.id == booking_id, Booking.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def get_by_hold(self, hold_id) -> Booking | None:
        result = await self.session.execute(
            select(Booking).where(Booking.hold_id == hold_id)
        )
        return result.scalar_one_or_none()

    async def create(self, **kwargs) -> Booking:
        booking = Booking(**kwargs)
        self.session.add(booking)
        await self.session.flush()
        return booking

    async def count_confirmed_quantity(self, event_id) -> int:
        result = await self.session.execute(
            select(func.coalesce(func.sum(Booking.quantity), 0)).where(
                Booking.event_id == event_id, Booking.status == "CONFIRMED"
            )
        )
        return int(result.scalar_one())

    async def cancel(self, booking: Booking, now) -> Booking:
        booking.status = "CANCELLED"
        booking.cancelled_at = now
        booking.updated_at = now
        await self.session.flush()
        return booking
