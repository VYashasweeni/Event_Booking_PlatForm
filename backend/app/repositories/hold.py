from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hold import Hold


class HoldRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, hold_id) -> Hold | None:
        result = await self.session.execute(select(Hold).where(Hold.id == hold_id))
        return result.scalar_one_or_none()

    async def get_for_user(self, hold_id, user_id) -> Hold | None:
        result = await self.session.execute(
            select(Hold)
            .where(Hold.id == hold_id, Hold.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def get_active_for_user_event(self, user_id, event_id) -> Hold | None:
        """An ACTIVE hold for this user+event (used to prevent duplicate holds/booking)."""
        result = await self.session.execute(
            select(Hold).where(
                Hold.user_id == user_id,
                Hold.event_id == event_id,
                Hold.status == "ACTIVE",
            )
        )
        return result.scalar_one_or_none()

    async def create(self, **kwargs) -> Hold:
        hold = Hold(**kwargs)
        self.session.add(hold)
        await self.session.flush()
        return hold

    async def cancel(self, hold: Hold, now) -> Hold:
        hold.status = "CANCELLED"
        hold.updated_at = now
        await self.session.flush()
        return hold

    async def confirm(self, hold: Hold, now) -> Hold:
        hold.status = "CONFIRMED"
        hold.updated_at = now
        await self.session.flush()
        return hold
