"""Additional concurrency and edge-case tests, verified against PostgreSQL."""

import asyncio
from uuid import UUID

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

pytestmark = pytest.mark.asyncio(loop_scope="session")

from app.services.auth import register_user
from app.services.event import create_event, update_event
from app.services.reservation import (
    create_hold, cancel_hold, confirm_hold, cancel_booking, get_availability,
)
from app.schemas.auth import UserRegister
from app.schemas.event import EventCreate, EventUpdate
from app.workers.expiration_worker import expire_batch
import app.db.session as db_session_module
from app.main import app
from app.utils.security import create_access_token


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
# Additional: Capacity 10 with 100 concurrent users
# ---------------------------------------------------------------------------

async def test_capacity_10_100_concurrent_users(session, clean_db):
    organizer = await _make_user("org_cap10@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Capacity-10 Event", capacity=10)

    users = await asyncio.gather(*[
        _make_user(f"cap10_user{i}@example.com") for i in range(100)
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

    assert len(successes) == 10, f"expected exactly 10 holds, got {len(successes)}"
    assert len(failures) == 90

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 10
    assert inv["available"] == 0
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]


async def test_concurrent_mixed_quantity_holds_never_oversell(session, clean_db):
    organizer = await _make_user("org_mixed@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Mixed Quantity Event", capacity=20)
    users = await asyncio.gather(*[
        _make_user(f"mixed_user{i}@example.com") for i in range(20)
    ])
    quantities = [1, 2, 3, 4, 5] * 4

    results = await asyncio.gather(*[
        create_hold(event.id, users[i].id, quantities[i], 120)
        for i in range(len(users))
    ], return_exceptions=True)
    allocated = sum(result.quantity for result in results if not isinstance(result, Exception))
    assert allocated <= 20
    inv = await _invariant(session, event.id)
    assert inv["available"] == inv["capacity"] - inv["active_holds"] - inv["confirmed_bookings"]
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]


# ---------------------------------------------------------------------------
# Additional: Multiple-seat holds
# ---------------------------------------------------------------------------

async def test_multiple_seat_holds(session, clean_db):
    organizer = await _make_user("org_multi@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Multi-seat Event", capacity=10)

    user = await _make_user("multi_user@example.com")

    # Hold 5 seats at once
    hold = await create_hold(event.id, user.id, 5, 120)
    assert hold.quantity == 5

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 5
    assert inv["available"] == 5

    # Another user holds the remaining 5
    user2 = await _make_user("multi_user2@example.com")
    hold2 = await create_hold(event.id, user2.id, 5, 120)
    assert hold2.quantity == 5

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 10
    assert inv["available"] == 0
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]

    # A third user trying to hold 1 seat should fail (0 available)
    user3 = await _make_user("multi_user3@example.com")
    with pytest.raises(Exception):
        await create_hold(event.id, user3.id, 1, 120)

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 10
    assert inv["available"] == 0


# ---------------------------------------------------------------------------
# Additional: Negative and zero quantities rejected
# ---------------------------------------------------------------------------

async def test_negative_and_zero_quantities_rejected(session, clean_db):
    organizer = await _make_user("org_neg@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Negative Qty Event", capacity=10)
    user = await _make_user("neg_user@example.com")

    # Zero quantity
    with pytest.raises(Exception):
        await create_hold(event.id, user.id, 0, 120)

    # Negative quantity
    with pytest.raises(Exception):
        await create_hold(event.id, user.id, -1, 120)

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 0
    assert inv["available"] == 10


# ---------------------------------------------------------------------------
# Additional: Quantity exceeding capacity rejected
# ---------------------------------------------------------------------------

async def test_quantity_exceeding_capacity_rejected(session, clean_db):
    organizer = await _make_user("org_over@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Over-capacity Event", capacity=5)
    user = await _make_user("over_user@example.com")

    with pytest.raises(Exception):
        await create_hold(event.id, user.id, 6, 120)  # 6 > capacity 5

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 0
    assert inv["available"] == 5

# ---------------------------------------------------------------------------
# Additional: Cancellation vs expiration (both release inventory)
# ---------------------------------------------------------------------------

async def test_cancellation_vs_expiration(session, clean_db):
    organizer = await _make_user("org_cancel@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Cancel vs Expire", capacity=5)

    user_a = await _make_user("cancel_a@example.com")
    user_b = await _make_user("cancel_b@example.com")

    # User A holds 2 seats
    hold_a = await create_hold(event.id, user_a.id, 2, 120)
    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 2
    assert inv["available"] == 3

    # User A cancels → inventory released
    await cancel_hold(hold_a.id, user_a.id)
    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 0
    assert inv["available"] == 5

    # User B holds 3 seats with short TTL, force-expire
    hold_b = await create_hold(event.id, user_b.id, 3, 120)
    await session.execute(text("""
        UPDATE holds SET expires_at = now() - interval '10 seconds' WHERE id = :hid
    """), {"hid": hold_b.id})
    await session.commit()

    # Lazy expiry via another inventory operation
    try:
        await create_hold(event.id, user_b.id, 1, 120)
    except Exception:
        pass

    row = await session.execute(text("SELECT status FROM holds WHERE id = :hid"), {"hid": hold_b.id})
    assert row.scalar_one() == "EXPIRED"

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]


async def test_selected_seats_are_persisted_locked_and_released(session, clean_db):
    organizer = await _make_user("org_seatmap@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Seat map event", capacity=20)
    user_a = await _make_user("seatmap_a@example.com")
    user_b = await _make_user("seatmap_b@example.com")

    hold_a = await create_hold(event.id, user_a.id, 1, 120, seat_numbers=["A1"])
    assert hold_a.seat_numbers == ["A1"]
    with pytest.raises(HTTPException) as conflict:
        await create_hold(event.id, user_b.id, 1, 120, seat_numbers=["A1"])
    assert conflict.value.status_code == 409

    availability = await get_availability(session, event.id)
    assert availability.occupied_seats == ["A1"]

    booking = await confirm_hold(hold_a.id, user_a.id, "seatmap-key", f"confirm:{hold_a.id}:{user_a.id}")
    assert booking.seat_numbers == ["A1"]
    with pytest.raises(HTTPException) as conflict:
        await create_hold(event.id, user_b.id, 1, 120, seat_numbers=["A1"])
    assert conflict.value.status_code == 409

    await cancel_booking(booking.id, user_a.id)
    new_hold = await create_hold(event.id, user_b.id, 1, 120, seat_numbers=["A1"])
    assert new_hold.seat_numbers == ["A1"]


async def test_legacy_quantity_hold_gets_a_real_seat_label(session, clean_db):
    organizer = await _make_user("org_legacy_seat@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Legacy seat assignment", capacity=12)
    first_user = await _make_user("legacy_seat_a@example.com")
    second_user = await _make_user("legacy_seat_b@example.com")
    first = await create_hold(event.id, first_user.id, 2, 120)
    second = await create_hold(event.id, second_user.id, 1, 120)
    assert first.seat_numbers == ["A1", "A2"]
    assert second.seat_numbers == ["A3"]


async def test_concurrent_expiration_and_cancellation_release_once(session, clean_db):
    organizer = await _make_user("org_exp_cancel_race@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Expire Cancel Race", capacity=2)
    owner = await _make_user("expire_cancel_owner@example.com")
    next_user = await _make_user("expire_cancel_next@example.com")
    hold = await create_hold(event.id, owner.id, 2, 120)
    await session.execute(text(
        "UPDATE holds SET expires_at = clock_timestamp() - interval '1 second' WHERE id = :hid"
    ), {"hid": hold.id})
    await session.commit()

    outcomes = await asyncio.gather(
        cancel_hold(hold.id, owner.id),
        create_hold(event.id, next_user.id, 2, 120),
        return_exceptions=True,
    )
    assert sum(not isinstance(outcome, Exception) for outcome in outcomes) >= 1
    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 2
    assert inv["available"] == 0
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]


async def test_multiple_expiration_workers_claim_event_safely(session, clean_db):
    organizer = await _make_user("org_worker_race@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Worker Race", capacity=2)
    owner = await _make_user("worker_race_owner@example.com")
    hold = await create_hold(event.id, owner.id, 1, 120)
    await session.execute(text(
        "UPDATE holds SET expires_at = clock_timestamp() - interval '1 second' WHERE id = :hid"
    ), {"hid": hold.id})
    await session.commit()

    async def run_worker_batch():
        async with db_session_module.async_session_maker() as worker_session:
            async with worker_session.begin():
                return await expire_batch(worker_session)

    counts = await asyncio.gather(run_worker_batch(), run_worker_batch())
    assert sum(counts) == 1
    status = await session.scalar(
        text("SELECT status FROM holds WHERE id = :hid"), {"hid": hold.id}
    )
    assert status == "EXPIRED"
    inv = await _invariant(session, event.id)
    assert inv["available"] == 2
# ---------------------------------------------------------------------------
# Additional: Repeated cancellation is idempotent (no double release)
# ---------------------------------------------------------------------------

async def test_repeated_cancellation_idempotent(session, clean_db):
    organizer = await _make_user("org_rep@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Repeated Cancel Event", capacity=10)
    user = await _make_user("rep_user@example.com")

    hold = await create_hold(event.id, user.id, 3, 120)

    # First cancellation succeeds
    await cancel_hold(hold.id, user.id)
    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 0
    assert inv["available"] == 10

    # Second cancellation should raise (already cancelled) but NOT double-release
    with pytest.raises(Exception):
        await cancel_hold(hold.id, user.id)

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] == 0
    assert inv["available"] == 10
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]


# ---------------------------------------------------------------------------
# Additional: Reused idempotency key with different payload → 409
# ---------------------------------------------------------------------------

async def test_idempotency_key_different_payload_409(session, clean_db):
    organizer = await _make_user("org_idem@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Idem Conflict Event", capacity=10)
    user = await _make_user("idem_user@example.com")

    hold = await create_hold(event.id, user.id, 1, 120)
    idempotency_key = "idem-conflict-key"

    # First confirmation succeeds
    booking = await confirm_hold(hold.id, user.id, idempotency_key, "confirm:v1")
    assert booking is not None

    # Same key, different fingerprint → 409
    with pytest.raises(Exception):
        await confirm_hold(hold.id, user.id, idempotency_key, "confirm:v2")

    # Exactly one booking exists
    row = await session.execute(text("""
        SELECT COUNT(*) AS cnt FROM bookings WHERE hold_id = :hid
    """), {"hid": hold.id})
    assert row.scalar_one() == 1

    inv = await _invariant(session, event.id)
    assert inv["confirmed_bookings"] == 1


async def test_idempotency_key_reused_for_another_hold_409(session, clean_db):
    organizer = await _make_user("org_idem_reuse@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Idem Reuse Event", capacity=5)
    user = await _make_user("idem_reuse_user@example.com")
    first_hold = await create_hold(event.id, user.id, 1, 120)
    second_hold = await create_hold(event.id, user.id, 1, 120)

    await confirm_hold(first_hold.id, user.id, "reused-key", f"confirm:{first_hold.id}:{user.id}")
    with pytest.raises(Exception):
        await confirm_hold(second_hold.id, user.id, "reused-key", f"confirm:{second_hold.id}:{user.id}")

    row = await session.execute(text("SELECT COUNT(*) FROM bookings"))
    assert row.scalar_one() == 1
    inv = await _invariant(session, event.id)
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]


async def test_two_keys_confirming_one_hold_create_one_booking(session, clean_db):
    organizer = await _make_user("org_two_keys@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Two Keys Event", capacity=5)
    user = await _make_user("two_keys_user@example.com")
    hold = await create_hold(event.id, user.id, 1, 120)

    results = await asyncio.gather(
        confirm_hold(hold.id, user.id, "first-key", f"confirm:{hold.id}:{user.id}"),
        confirm_hold(hold.id, user.id, "second-key", f"confirm:{hold.id}:{user.id}"),
        return_exceptions=True,
    )
    assert sum(not isinstance(result, Exception) for result in results) == 1
    row = await session.execute(text("SELECT COUNT(*) FROM bookings WHERE hold_id = :hid"), {"hid": hold.id})
    assert row.scalar_one() == 1
    inv = await _invariant(session, event.id)
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]


async def test_same_key_concurrently_used_across_events_recovers_conflict(session, clean_db):
    organizer = await _make_user("org_cross_event_key@example.com", "ORGANIZER")
    event_a = await _make_event(session, organizer.id, "Cross Event A", capacity=2)
    event_b = await _make_event(session, organizer.id, "Cross Event B", capacity=2)
    user = await _make_user("cross_event_key_user@example.com")
    hold_a = await create_hold(event_a.id, user.id, 1, 120)
    hold_b = await create_hold(event_b.id, user.id, 1, 120)

    results = await asyncio.gather(
        confirm_hold(hold_a.id, user.id, "cross-event-key", f"confirm:{hold_a.id}:{user.id}"),
        confirm_hold(hold_b.id, user.id, "cross-event-key", f"confirm:{hold_b.id}:{user.id}"),
        return_exceptions=True,
    )
    assert sum(not isinstance(result, Exception) for result in results) == 1
    assert sum(isinstance(result, Exception) for result in results) == 1
    total = await session.scalar(text("SELECT COUNT(*) FROM bookings"))
    assert total == 1
    for event_id in (event_a.id, event_b.id):
        inv = await _invariant(session, event_id)
        assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]


async def test_confirmation_failure_rolls_back_hold_booking_and_idempotency(
    session, clean_db, monkeypatch
):
    organizer = await _make_user("org_confirm_rollback@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Confirmation Rollback", capacity=2)
    user = await _make_user("confirm_rollback_user@example.com")
    hold = await create_hold(event.id, user.id, 1, 120)

    from app.repositories.idempotency import IdempotencyRepository

    async def fail_idempotency_insert(self, **kwargs):
        raise RuntimeError("simulated idempotency storage failure")

    monkeypatch.setattr(IdempotencyRepository, "create", fail_idempotency_insert)
    with pytest.raises(RuntimeError, match="simulated"):
        await confirm_hold(hold.id, user.id, "rollback-key", f"confirm:{hold.id}:{user.id}")
    monkeypatch.undo()

    hold_status = await session.scalar(
        text("SELECT status FROM holds WHERE id = :id"), {"id": hold.id}
    )
    booking_count = await session.scalar(
        text("SELECT COUNT(*) FROM bookings WHERE hold_id = :id"), {"id": hold.id}
    )
    idem_count = await session.scalar(
        text("SELECT COUNT(*) FROM idempotency_records WHERE idempotency_key = 'rollback-key'")
    )
    assert hold_status == "ACTIVE"
    assert booking_count == 0
    assert idem_count == 0

    retried = await confirm_hold(hold.id, user.id, "rollback-key", f"confirm:{hold.id}:{user.id}")
    assert retried.id


async def test_cancelled_event_rejects_new_holds_and_unconfirmed_confirmations(
    session, clean_db
):
    organizer = await _make_user("org_cancel_event_gate@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Cancelled Event", capacity=2)
    user = await _make_user("cancel_event_user@example.com")
    hold = await create_hold(event.id, user.id, 1, 120)

    async with db_session_module.async_session_maker() as event_session:
        await update_event(
            event_session, event.id, organizer.id, EventUpdate(status="CANCELLED")
        )

    with pytest.raises(HTTPException) as new_hold_error:
        await create_hold(event.id, user.id, 1, 120)
    assert new_hold_error.value.status_code == 409
    assert new_hold_error.value.detail["code"] == "EVENT_NOT_BOOKABLE"

    with pytest.raises(HTTPException) as confirmation_error:
        await confirm_hold(
            hold.id, user.id, "cancelled-event-key", f"confirm:{hold.id}:{user.id}"
        )
    assert confirmation_error.value.status_code == 409
    assert confirmation_error.value.detail["code"] == "EVENT_NOT_BOOKABLE"

    hold_status = await session.scalar(
        text("SELECT status FROM holds WHERE id = :id"), {"id": hold.id}
    )
    booking_count = await session.scalar(
        text("SELECT COUNT(*) FROM bookings WHERE hold_id = :id"), {"id": hold.id}
    )
    assert hold_status == "ACTIVE"
    assert booking_count == 0


async def test_hold_ttl_must_be_positive_and_bounded(session, clean_db):
    organizer = await _make_user("org_bad_ttl@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "TTL Bound Event", capacity=1)
    user = await _make_user("bad_ttl_user@example.com")

    for ttl in (0, -1, 3601):
        with pytest.raises(HTTPException) as error:
            await create_hold(event.id, user.id, 1, ttl)
        assert error.value.status_code == 422
        assert error.value.detail["code"] == "INVALID_HOLD_TTL"

    hold_count = await session.scalar(
        text("SELECT COUNT(*) FROM holds WHERE event_id = :id"), {"id": event.id}
    )
    assert hold_count == 0


async def test_successful_confirmation_retry_survives_event_cancellation(session, clean_db):
    organizer = await _make_user("org_cancel_replay@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Cancelled Replay Event", capacity=2)
    user = await _make_user("cancel_replay_user@example.com")
    hold = await create_hold(event.id, user.id, 1, 120)
    key = "cancel-event-replay-key"
    fingerprint = f"confirm:{hold.id}:{user.id}"

    original = await confirm_hold(hold.id, user.id, key, fingerprint)
    async with db_session_module.async_session_maker() as event_session:
        await update_event(
            event_session, event.id, organizer.id, EventUpdate(status="CANCELLED")
        )

    replay = await confirm_hold(hold.id, user.id, key, fingerprint)
    assert replay.id == original.id
    booking_count = await session.scalar(
        text("SELECT COUNT(*) FROM bookings WHERE hold_id = :id"), {"id": hold.id}
    )
    assert booking_count == 1


# ---------------------------------------------------------------------------
# Additional: Capacity reduction below allocated inventory → 409 on PATCH
# ---------------------------------------------------------------------------

async def test_capacity_reduction_below_allocated(session, clean_db):
    organizer = await _make_user("org_capred@example.com", "ORGANIZER")
    event = await _make_event(session, organizer.id, "Capacity Reduction Event", capacity=10)
    user = await _make_user("capred_user@example.com")

    # Hold 5 seats
    hold = await create_hold(event.id, user.id, 5, 120)

    # Try to reduce capacity below allocated (3 < 5 active holds)
    with pytest.raises(Exception):
        await update_event(session, event.id, organizer.id, EventUpdate(capacity=3))

    # Capacity should be unchanged
    row = await session.execute(text("SELECT capacity FROM events WHERE id = :eid"), {"eid": event.id})
    assert row.scalar_one() == 10

    # Reducing capacity to exactly allocated (5) should succeed
    await update_event(session, event.id, organizer.id, EventUpdate(capacity=5))
    row = await session.execute(text("SELECT capacity FROM events WHERE id = :eid"), {"eid": event.id})
    assert row.scalar_one() == 5

    inv = await _invariant(session, event.id)
    assert inv["active_holds"] + inv["confirmed_bookings"] <= inv["capacity"]
