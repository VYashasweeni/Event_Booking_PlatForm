from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event


class EventRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_for_update(self, event_id) -> Event | None:
        """Lock the event row for update (SELECT FOR UPDATE). Serializes inventory mutations."""
        result = await self.session.execute(
            select(Event).where(Event.id == event_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def get_for_share(self, event_id) -> Event | None:
        """Hold a read lock so availability and capacity form one stable snapshot."""
        result = await self.session.execute(
            select(Event).where(Event.id == event_id).with_for_update(read=True)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, event_id) -> Event | None:
        result = await self.session.execute(select(Event).where(Event.id == event_id))
        return result.scalar_one_or_none()

    async def get_owned_by(self, event_id, organizer_id) -> Event | None:
        result = await self.session.execute(
            select(Event).where(Event.id == event_id, Event.organizer_id == organizer_id)
        )
        return result.scalar_one_or_none()

    async def list_published(self, limit: int = 100, offset: int = 0):
        result = await self.session.execute(
            select(Event)
            .where(Event.status == "PUBLISHED")
            .order_by(Event.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return result.scalars().all()

    async def create(self, **kwargs) -> Event:
        event = Event(**kwargs)
        self.session.add(event)
        await self.session.flush()
        return event

    async def update(self, event: Event, **kwargs) -> Event:
        for key, value in kwargs.items():
            setattr(event, key, value)
        await self.session.flush()
        return event

    async def delete(self, event: Event) -> None:
        await self.session.delete(event)
        await self.session.flush()
