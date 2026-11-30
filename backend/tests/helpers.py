"""Test data helpers — call services directly."""

from app.services.auth import register_user
from app.services.event import create_event
from app.services.reservation import create_hold
from app.schemas.auth import UserRegister
from app.schemas.event import EventCreate


async def make_user(email="user@example.com", password="Password123!", role="USER"):
    return await register_user(UserRegister(email=email, password=password, role=role))


async def make_event(session, organizer_id, title="Concert", capacity=10):
    event = await create_event(
        session, EventCreate(title=title, capacity=capacity), organizer_id
    )
    await session.commit()
    return event


async def make_hold(event_id, user_id, quantity=1, ttl_seconds=120):
    return await create_hold(event_id, user_id, quantity, ttl_seconds)
