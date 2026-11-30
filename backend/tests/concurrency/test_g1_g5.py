"""Concurrency scenarios G1–G5, verified directly against PostgreSQL."""

import asyncio
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

pytestmark = pytest.mark.asyncio(loop_scope="session")

from app.services.auth import register_user
from app.services.event import create_event
from app.services.reservation import (
    create_hold, cancel_hold, confirm_hold, cancel_booking, get_availability,
)
from app.schemas.auth import UserRegister
from app.schemas.event import EventCreate
from app.main import app
from app.utils.security import create_access_token
import app.db.session as db_session_module


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

async def _make_user(email, role="USER"):
    return await register_user(UserRegister(email=email, password="Password123!", role=role))


async def _make_event(session, organizer_id, title="Event", capacity=10):
    event = await create_event(session, EventCreate(title=title, capacity=capacity), organizer_id)
    await session.commit()
    return event


async def _invariant(session, event_id: UUID):
    """Query PostgreSQL directly for the inventory invariant."""
    row = await session.execute(text("""
        SELECT e.capacity,
               COALESCE(h.active_holds, 0) AS active_holds,
               COALESCE(b.confirmed_bookings, 0) AS confirmed_bookings,
               e.capacity - COALESCE(h.active_holds, 0) - COALESCE(b.confirmed_bookings, 0) AS available
        FROM events e
        LEFT JOIN (
            SELECT event_id, SUM(quantity) AS active_holds
            FROM holds
            WHERE status = 'ACTIVE' AND expires_at > clock_timestamp()
            GROUP BY event_id
        ) h ON h.event_id = e.id
        LEFT JOIN (
            SELECT event_id, SUM(quantity) AS confirmed_bookings
            FROM bookings WHERE status = 'CONFIRMED' GROUP BY event_id
        ) b ON b.event_id = e.id
        WHERE e.id = :eid
    """), {"eid": event_id})
    return row.mappings().one()


# ---------------------------------------------------------------------------
# G1 — Capacity 1, 100 concurrent users → exactly one hold succeeds
# ---------------------------------------------------------------------------

@pytest.mark.asyncio(loop_scope="session")
async def test_g1_capacity_1_100_concurrent_holds(session, clean_db):
    organizer = await _make_user("org_g1@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Capacity-1 Event", capacity=1)

    users = await asyncio.gather(*[
        _make_user(f"user{i}@example.com") for i in range(100)
    ])

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        results = await asyncio.gather(*[
            client.post(
                f"/api/events/{event.id}/holds",
                json={"quantity": 1},
                headers={"Authorization": f"Bearer {create_access_token(users[i].id)}"},
            )
            for i in range(100)
        ])

    successes = [r for r in results if r.status_code == 201]
    failures = [r for r in results if r.status_code == 409]

    assert len(successes) == 1, f"expected exactly 1 hold, got {len(successes)}"
    assert len(failures) == 99

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 1
    assert inv["confirmed_bookings"] == 0
    assert inv["available"] == 0
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]


# ---------------------------------------------------------------------------
# G2 — Hold expires and inventory becomes available without waiting for sweeper
# ---------------------------------------------------------------------------

@pytest.mark.asyncio(loop_scope="session")
async def test_g2_hold_expires_inventory_released_without_sweeper(session, clean_db):
    organizer = await _make_user("org_g2@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Expiry Event", capacity=1)

    user = await _make_user("user_g2@example.com")

    # Create a hold with a normal TTL
    hold = await create_hold(event.id, user.id, 1, 120)

    # Force the hold's expires_at into the past (simulating a lapsed TTL)
    await session.execute(text("""
        UPDATE holds SET expires_at = now() - interval '10 seconds' WHERE id = :hid
    """), {"hid": hold.id})
    await session.commit()

    # Hold is still ACTIVE (status hasn't been transitioned yet)
    row = await session.execute(text("SELECT status FROM holds WHERE id = :hid"), {"hid": hold.id})
    assert row.scalar_one() == "ACTIVE"

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 0  # expiry immediately releases inventory by timestamp

    async with db_session_module.async_session_maker() as availability_session:
        snapshot = await get_availability(availability_session, event.id)
    assert snapshot.active_holds == 0
    assert snapshot.available == 1
    row = await session.execute(text("SELECT status FROM holds WHERE id = :hid"), {"hid": hold.id})
    assert row.scalar_one() == "ACTIVE"  # availability never performs lazy-expiry writes

    # Any inventory-changing operation lazily expires eligible holds
    try:
        await create_hold(event.id, user.id, 1, 120)
    except Exception:
        pass

    # The first hold should now be EXPIRED (lazy expiry ran inside create_hold)
    row = await session.execute(text("SELECT status FROM holds WHERE id = :hid"), {"hid": hold.id})
    status = row.scalar_one()
    assert status == "EXPIRED", f"expected EXPIRED, got {status}"

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]



# ---------------------------------------------------------------------------
# G3 — 50 simultaneous confirmations, same idempotency key → exactly one booking
# ---------------------------------------------------------------------------

@pytest.mark.asyncio(loop_scope="session")
async def test_g3_50_concurrent_confirmations_one_booking(session, clean_db):
    organizer = await _make_user("org_g3@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Idempotency Event", capacity=10)
    user = await _make_user("user@example.com")

    hold = await create_hold(event.id, user.id, 1, 120)
    idempotency_key = "fixed-idempotency-key-123"

    results = await asyncio.gather(*[
        confirm_hold(hold.id, user.id, idempotency_key, f"confirm:{hold.id}:{user.id}")
        for _ in range(50)
    ], return_exceptions=True)

    successes = [r for r in results if not isinstance(r, Exception)]
    failures = [r for r in results if isinstance(r, Exception)]

    assert len(successes) == 50, f"expected 50 successful responses, got {len(successes)}"

    # Exactly one booking exists in the DB
    row = await session.execute(text("""
        SELECT COUNT(*) AS cnt FROM bookings WHERE hold_id = :hid
    """), {"hid": hold.id})
    count = row.scalar_one()
    assert count == 1, f"expected exactly 1 booking, got {count}"

    inv = await _invariant(session, event.id)
    assert inv["confirmed_bookings"] == 1
    assert inv["active_holds"] == 0  # hold transitioned to CONFIRMED
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]



# ---------------------------------------------------------------------------
# G4 — User A cannot confirm or cancel User B's hold or booking
# ---------------------------------------------------------------------------

@pytest.mark.asyncio(loop_scope="session")
async def test_g4_user_cannot_access_other_users_resources(session, clean_db):
    organizer = await _make_user("org_g4@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Isolation Event", capacity=10)

    user_a = await _make_user("a@example.com")
    user_b = await _make_user("b@example.com")

    hold_a = await create_hold(event.id, user_a.id, 2, 120)

    # User B tries to cancel User A's hold
    with pytest.raises(Exception):
        await cancel_hold(hold_a.id, user_b.id)

    # User B tries to confirm User A's hold
    with pytest.raises(Exception):
        await confirm_hold(hold_a.id, user_b.id, "key-b", f"confirm:{hold_a.id}:{user_b.id}")

    # User A confirms their own hold
    booking_a = await confirm_hold(hold_a.id, user_a.id, "key-a", f"confirm:{hold_a.id}:{user_a.id}")

    # User B tries to cancel User A's booking
    with pytest.raises(Exception):
        await cancel_booking(booking_a.id, user_b.id)

    # User A cancels their own booking
    await cancel_booking(booking_a.id, user_a.id)

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]



# ---------------------------------------------------------------------------
# G5 — Inventory reconciliation is exact
# ---------------------------------------------------------------------------

@pytest.mark.asyncio(loop_scope="session")
async def test_g5_inventory_reconciliation_exact(session, clean_db):
    organizer = await _make_user("org_g5@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Reconciliation Event", capacity=10)

    user_a = await _make_user("a@example.com")
    user_b = await _make_user("b@example.com")

    # User A holds 3 seats
    hold_a = await create_hold(event.id, user_a.id, 3, 120)
    # User B holds 2 seats
    hold_b = await create_hold(event.id, user_b.id, 2, 120)

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 5
    assert inv["confirmed_bookings"] == 0
    assert inv["available"] == 5
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]

    # User A confirms their hold → 3 confirmed bookings, hold_a no longer active
    await confirm_hold(hold_a.id, user_a.id, "key-a", f"confirm:{hold_a.id}:{user_a.id}")

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 2  # only hold_b still active
    assert inv["confirmed_bookings"] == 3
    assert inv["available"] == 5
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]

    # User B cancels their hold → 0 active holds, 3 confirmed bookings
    await cancel_hold(hold_b.id, user_b.id)

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 0
    assert inv["confirmed_bookings"] == 3
    assert inv["available"] == 7
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]

