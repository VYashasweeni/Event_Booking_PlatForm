"""Reservation domain logic.

Every inventory-changing operation follows the same PostgreSQL transaction protocol:

1. BEGIN
2. SELECT ... FOR UPDATE on the events row (serialize on event)
3. SELECT now() (database time after acquiring the lock)
4. Lazy-expire eligible ACTIVE holds for the event (expires_at <= now)
5. COUNT active holds + confirmed bookings
6. available = capacity - active_holds - confirmed_bookings
7. Reject if requested > available
8. Apply the mutation (+ idempotency record for confirmations)
9. COMMIT

Lock order: Event -> Hold -> Booking/idempotency records.
"""

from datetime import datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.db.session import async_session_maker
from app.models.event import Event
from app.models.hold import Hold
from app.models.booking import Booking
from app.repositories.event import EventRepository
from app.repositories.hold import HoldRepository
from app.repositories.booking import BookingRepository
from app.repositories.idempotency import IdempotencyRepository
from app.utils.exceptions import (
    NotFoundError,
    InsufficientInventoryError,
    InvalidTransitionError,
    IdempotencyConflictError,
)
from app.schemas.hold import HoldOut
from app.schemas.booking import BookingOut
from app.schemas.event import AvailabilityOut
from app.services.inventory import database_time, expire_event_holds, inventory_snapshot
from app.services.seating import seat_index, seat_label


def _transition_detail(message: str) -> dict[str, str]:
    lowered = message.lower()
    if "expired" in lowered:
        code = "HOLD_EXPIRED"
    elif "confirmed" in lowered and "hold" in lowered:
        code = "HOLD_ALREADY_CONFIRMED"
    else:
        code = "INVALID_STATE_TRANSITION"
    return {"code": code, "message": message}


async def _run_in_txn(fn, session: AsyncSession | None = None):
    """Run fn(session) inside a transaction that commits on success, rolls back on error."""
    if session is not None:
        if session.in_transaction():
            raise RuntimeError("Reservation service requires a session with no active transaction")
        async with session.begin():
            return await fn(session)
    async with async_session_maker() as session:
        async with session.begin():
            return await fn(session)


async def _inventory_check(
    session: AsyncSession,
    event: Event,
    required_quantity: int,
    now: datetime,
) -> int:
    """Compute available seats after lazy expiration. Caller must already hold the event lock."""
    inventory = await inventory_snapshot(session, event, now)
    if inventory.available < required_quantity:
        raise InsufficientInventoryError(
            available=inventory.available, requested=required_quantity
        )
    return inventory.available


# ---------------------------------------------------------------- holds


async def _occupied_seats(session: AsyncSession, event_id: UUID, now: datetime, capacity: int) -> set[str]:
    rows = await session.execute(
        select(Hold.seat_numbers, Hold.quantity)
        .outerjoin(Booking, Booking.hold_id == Hold.id)
        .where(
            Hold.event_id == event_id,
            or_(
                and_(Hold.status == "ACTIVE", Hold.expires_at > now),
                and_(Hold.status == "CONFIRMED", Booking.status == "CONFIRMED"),
            ),
        )
    )
    occupied: set[str] = set()
    legacy_count = 0
    for labels, quantity in rows.all():
        if labels:
            occupied.update(labels)
        else:
            legacy_count += quantity
    for index in range(capacity):
        if legacy_count <= 0:
            break
        label = seat_label(index)
        if label not in occupied:
            occupied.add(label)
            legacy_count -= 1
    return occupied


async def create_hold(
    event_id: UUID, user_id: UUID, quantity: int | None, ttl_seconds: int | None,
    session: AsyncSession | None = None, seat_numbers: list[str] | None = None,
) -> HoldOut:
    ttl = settings.HOLD_TTL_SECONDS if ttl_seconds is None else ttl_seconds

    async def fn(session: AsyncSession):
        event_repo = EventRepository(session)
        hold_repo = HoldRepository(session)

        # 1. Lock the event row
        event = await event_repo.get_for_update(event_id)
        if not event:
            raise NotFoundError("Event not found")

        # 2. Database time after acquiring the lock
        now = await database_time(session)

        # 3. Lazy expiration of eligible holds
        await expire_event_holds(session, event_id, now)

        if event.status != "PUBLISHED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "EVENT_NOT_BOOKABLE",
                    "message": "This event is not accepting reservations.",
                },
            )

        requested_seats = list(seat_numbers or [])
        if requested_seats and len(set(requested_seats)) != len(requested_seats):
            raise HTTPException(status_code=422, detail={"code": "DUPLICATE_SEAT", "message": "Each seat can only be selected once."})
        requested_quantity = len(requested_seats) if requested_seats else quantity
        if requested_quantity is None or requested_quantity <= 0 or requested_quantity > settings.MAX_HOLD_QUANTITY:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"code": "INVALID_QUANTITY", "message": "Quantity is outside the allowed range."},
            )
        if ttl <= 0 or ttl > settings.MAX_HOLD_TTL_SECONDS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={
                    "code": "INVALID_HOLD_TTL",
                    "message": f"Hold TTL must be between 1 and {settings.MAX_HOLD_TTL_SECONDS} seconds.",
                },
            )

        # 4. Inventory check
        await _inventory_check(session, event, requested_quantity, now)
        occupied = await _occupied_seats(session, event_id, now, event.capacity)
        if requested_seats:
            invalid = [label for label in requested_seats if (seat_index(label) is None or seat_index(label) >= event.capacity)]
            if invalid:
                raise HTTPException(status_code=422, detail={"code": "INVALID_SEAT", "message": "One or more selected seats do not exist for this event."})
            if set(requested_seats) & occupied:
                raise HTTPException(status_code=409, detail={"code": "SEATS_UNAVAILABLE", "message": "One or more selected seats were just reserved. Refresh the seat map and try again."})
        else:
            requested_seats = []
            for index in range(event.capacity):
                label = seat_label(index)
                if label not in occupied:
                    requested_seats.append(label)
                    if len(requested_seats) == requested_quantity:
                        break

        # 5. Create the hold
        expires_at = now + timedelta(seconds=ttl)
        hold = await hold_repo.create(
            event_id=event_id,
            user_id=user_id,
            quantity=requested_quantity,
            seat_numbers=requested_seats,
            status="ACTIVE",
            created_at=now,
            expires_at=expires_at,
            updated_at=now,
        )
        return HoldOut.model_validate(hold)

    try:
        return await _run_in_txn(fn, session)
    except NotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "EVENT_NOT_FOUND", "message": "Event not found."})
    except InsufficientInventoryError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "INSUFFICIENT_INVENTORY", "message": "Not enough seats available."},
        )


async def cancel_hold(hold_id: UUID, user_id: UUID, session: AsyncSession | None = None) -> HoldOut:
    async def fn(session: AsyncSession):
        event_repo = EventRepository(session)
        hold_repo = HoldRepository(session)
        booking_repo = BookingRepository(session)

        hold = await hold_repo.get_for_user(hold_id, user_id)
        if not hold:
            raise NotFoundError("Hold not found or not owned by you")

        # Lock the event row to serialize inventory changes
        event = await event_repo.get_for_update(hold.event_id)
        if not event:
            raise NotFoundError("Event not found")
        hold = await hold_repo.get_for_user(hold_id, user_id)
        if not hold:
            raise NotFoundError("Hold not found or not owned by you")

        now = await database_time(session)

        await expire_event_holds(session, hold.event_id, now)
        await session.refresh(hold)

        if hold.status != "ACTIVE":
            raise InvalidTransitionError(f"Hold is already {hold.status}")

        # A hold cannot be cancelled if it already has a confirmed booking
        existing_booking = await booking_repo.get_by_hold(hold_id)
        if existing_booking and existing_booking.status == "CONFIRMED":
            raise InvalidTransitionError("Cannot cancel a hold that has a confirmed booking")

        await hold_repo.cancel(hold, now)
        return HoldOut.model_validate(hold)

    try:
        return await _run_in_txn(fn, session)
    except NotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "HOLD_NOT_OWNED", "message": "Hold not found."})
    except InvalidTransitionError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_transition_detail(str(e)))


# ---------------------------------------------------------------- confirm (booking)


async def confirm_hold(
    hold_id: UUID,
    user_id: UUID,
    idempotency_key: str | None,
    request_fingerprint: str | None,
    session: AsyncSession | None = None,
) -> BookingOut:
    async def fn(session: AsyncSession):
        event_repo = EventRepository(session)
        hold_repo = HoldRepository(session)
        booking_repo = BookingRepository(session)
        idem_repo = IdempotencyRepository(session)

        hold = await hold_repo.get_for_user(hold_id, user_id)
        if not hold:
            raise NotFoundError("Hold not found or not owned by you")

        # Lock the event row
        event = await event_repo.get_for_update(hold.event_id)
        if not event:
            raise NotFoundError("Event not found")
        hold = await hold_repo.get_for_user(hold_id, user_id)
        if not hold:
            raise NotFoundError("Hold not found or not owned by you")

        now = await database_time(session)

        # Lazy expiration
        await expire_event_holds(session, hold.event_id, now)
        await session.refresh(hold)

        if not idempotency_key or len(idempotency_key) > 255:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_IDEMPOTENCY_KEY", "message": "A valid Idempotency-Key header is required."},
            )

        # Idempotency lookup (scoped to authenticated user)
        if idempotency_key:
            existing = await idem_repo.get(user_id, idempotency_key)
            if existing:
                if existing.request_fingerprint != request_fingerprint:
                    raise IdempotencyConflictError()
                # Same key + same request: return stored booking (retry after lost response)
                stored_booking = await booking_repo.get_by_id(existing.response_body["id"])
                stored_hold = await hold_repo.get_by_id(stored_booking.hold_id)
                return BookingOut.model_validate(stored_booking).model_copy(
                    update={"seat_numbers": stored_hold.seat_numbers}
                )

        # A replay of an already successful request above always returns its original
        # booking. New confirmations must still target a bookable event.
        if event.status != "PUBLISHED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "EVENT_NOT_BOOKABLE",
                    "message": "This event is not accepting booking confirmations.",
                },
            )

        # Hold must be ACTIVE
        if hold.status != "ACTIVE":
            raise InvalidTransitionError(f"Hold is already {hold.status}")

        # A hold can produce at most one booking (also enforced by DB UNIQUE on hold_id)
        existing_booking = await booking_repo.get_by_hold(hold_id)
        if existing_booking:
            raise InvalidTransitionError("Hold already confirmed")

        # Confirmation transfers this allocation from ACTIVE holds to CONFIRMED bookings;
        # it does not request additional inventory.
        await _inventory_check(session, event, 0, now)

        # Transition hold -> CONFIRMED, create booking
        await hold_repo.confirm(hold, now)
        booking = await booking_repo.create(
            hold_id=hold.id,
            user_id=hold.user_id,
            event_id=hold.event_id,
            quantity=hold.quantity,
            status="CONFIRMED",
            confirmed_at=now,
            created_at=now,
            updated_at=now,
        )

        # Idempotency record committed atomically with the booking
        if idempotency_key:
            booking_response = BookingOut.model_validate(booking).model_copy(
                update={"seat_numbers": hold.seat_numbers}
            )
            response_body = booking_response.model_dump()
            response_body = _jsonify(response_body)
            await idem_repo.create(
                user_id=user_id,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint or "",
                response_status_code=200,
                response_body=response_body,
                created_at=now,
            )

        return booking_response

    try:
        return await _run_in_txn(fn, session)
    except IntegrityError as exc:
        original = getattr(exc, "orig", None)
        if getattr(original, "constraint_name", None) != "uq_idempotency_user_key":
            raise

        async def recover(recovery_session: AsyncSession):
            idem = await IdempotencyRepository(recovery_session).get(user_id, idempotency_key)
            if idem is None:
                raise exc
            if idem.request_fingerprint != request_fingerprint:
                raise IdempotencyConflictError()
            stored = await BookingRepository(recovery_session).get_by_id(
                UUID(idem.response_body["id"])
            )
            if stored is None:
                raise RuntimeError("Committed idempotency record has no booking")
            recovered_hold = await HoldRepository(recovery_session).get_by_id(stored.hold_id)
            return BookingOut.model_validate(stored).model_copy(
                update={"seat_numbers": recovered_hold.seat_numbers}
            )

        try:
            if session is not None:
                async with session.begin():
                    return await recover(session)
            async with async_session_maker() as recovery_session:
                async with recovery_session.begin():
                    return await recover(recovery_session)
        except IdempotencyConflictError as conflict:
            raise HTTPException(
                status_code=409,
                detail={"code": "IDEMPOTENCY_KEY_REUSED", "message": str(conflict)},
            ) from conflict
    except NotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "HOLD_NOT_OWNED", "message": "Hold not found."})
    except InvalidTransitionError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_transition_detail(str(e)))
    except IdempotencyConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail={"code": "IDEMPOTENCY_KEY_REUSED", "message": str(e)})
    except InsufficientInventoryError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "INSUFFICIENT_INVENTORY", "message": "Not enough seats available."},
        )


# ---------------------------------------------------------------- cancel booking


async def cancel_booking(booking_id: UUID, user_id: UUID, session: AsyncSession | None = None) -> BookingOut:
    async def fn(session: AsyncSession):
        event_repo = EventRepository(session)
        booking_repo = BookingRepository(session)
        hold_repo = HoldRepository(session)

        booking = await booking_repo.get_for_user(booking_id, user_id)
        if not booking:
            raise NotFoundError("Booking not found or not owned by you")

        event = await event_repo.get_for_update(booking.event_id)
        if not event:
            raise NotFoundError("Event not found")
        booking = await booking_repo.get_for_user(booking_id, user_id)
        if not booking:
            raise NotFoundError("Booking not found or not owned by you")

        now = await database_time(session)
        await expire_event_holds(session, booking.event_id, now)

        if booking.status != "CONFIRMED":
            raise InvalidTransitionError(f"Booking is already {booking.status}")

        await booking_repo.cancel(booking, now)
        hold = await hold_repo.get_by_id(booking.hold_id)
        return BookingOut.model_validate(booking).model_copy(
            update={"seat_numbers": hold.seat_numbers}
        )

    try:
        return await _run_in_txn(fn, session)
    except NotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "BOOKING_NOT_OWNED", "message": "Booking not found."})
    except InvalidTransitionError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_transition_detail(str(e)))


# ---------------------------------------------------------------- private resource reads


async def get_user_hold(session: AsyncSession, hold_id: UUID, user_id: UUID) -> HoldOut:
    """Return one hold only when it belongs to the authenticated user."""
    result = await session.execute(
        select(Hold, Event.title, Booking.confirmed_at, Booking.cancelled_at)
        .join(Event, Event.id == Hold.event_id)
        .outerjoin(Booking, Booking.hold_id == Hold.id)
        .where(Hold.id == hold_id, Hold.user_id == user_id)
    )
    row = result.one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "HOLD_NOT_FOUND", "message": "Hold not found."},
        )

    hold, event_title, confirmed_at, booking_cancelled_at = row
    cancelled_at = booking_cancelled_at or (hold.updated_at if hold.status == "CANCELLED" else None)
    response = HoldOut.model_validate(hold).model_copy(
        update={
            "event_title": event_title,
            "confirmed_at": confirmed_at,
            "cancelled_at": cancelled_at,
        }
    )
    now = await database_time(session)
    if hold.status == "ACTIVE" and hold.expires_at <= now:
        response = response.model_copy(update={"status": "EXPIRED"})
    return response


async def get_user_booking(session: AsyncSession, booking_id: UUID, user_id: UUID) -> BookingOut:
    """Return one booking only when it belongs to the authenticated user."""
    result = await session.execute(
        select(Booking, Event.title, Event.starts_at, Hold.expires_at, Hold.seat_numbers)
        .join(Event, Event.id == Booking.event_id)
        .join(Hold, Hold.id == Booking.hold_id)
        .where(Booking.id == booking_id, Booking.user_id == user_id)
    )
    row = result.one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BOOKING_NOT_FOUND", "message": "Booking not found."},
        )
    booking, event_title, event_starts_at, expires_at, seat_numbers = row
    return BookingOut.model_validate(booking).model_copy(
        update={"event_title": event_title, "event_starts_at": event_starts_at, "expires_at": expires_at, "seat_numbers": seat_numbers}
    )


def _jsonify(obj):
    """Convert datetime/UUID values to JSON-safe primitives."""
    if isinstance(obj, dict):
        return {k: _jsonify(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_jsonify(v) for v in obj]
    if isinstance(obj, UUID):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    return obj



# ---------------------------------------------------------------- availability & user lists


async def get_availability(session: AsyncSession, event_id: UUID) -> AvailabilityOut:
    """Non-mutating point-in-time availability snapshot using PostgreSQL time."""
    async def fn(s: AsyncSession):
        event_repo = EventRepository(s)
        event = await event_repo.get_for_share(event_id)
        if not event:
            raise NotFoundError("Event not found")
        now = await database_time(s)
        inventory = await inventory_snapshot(s, event, now)
        return AvailabilityOut(
            event_id=event.id,
            capacity=inventory.capacity,
            active_holds=inventory.active_holds,
            confirmed_bookings=inventory.confirmed_bookings,
            available=inventory.available,
            occupied_seats=sorted(await _occupied_seats(s, event_id, now, event.capacity)),
        )
    try:
        if session.in_transaction():
            return await fn(session)
        async with session.begin():
            return await fn(session)
    except NotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"code": "EVENT_NOT_FOUND", "message": "Event not found."})


async def list_user_holds(session: AsyncSession, user_id: UUID):
    now = await database_time(session)
    result = await session.execute(
        select(Hold, Event.title, Booking.confirmed_at, Booking.cancelled_at)
        .join(Event, Event.id == Hold.event_id)
        .outerjoin(Booking, Booking.hold_id == Hold.id)
        .where(Hold.user_id == user_id)
        .order_by(Hold.created_at.desc())
    )
    history = []
    for hold, event_title, confirmed_at, booking_cancelled_at in result.all():
        cancelled_at = booking_cancelled_at
        if hold.status == "CANCELLED":
            cancelled_at = hold.updated_at
        item = HoldOut.model_validate(hold).model_copy(
            update={
                "event_title": event_title,
                "confirmed_at": confirmed_at,
                "cancelled_at": cancelled_at,
            }
        )
        if hold.status == "ACTIVE" and hold.expires_at <= now:
            item = item.model_copy(update={"status": "EXPIRED"})
        history.append(item)
    return history


async def list_user_bookings(session: AsyncSession, user_id: UUID):
    result = await session.execute(
            select(Booking, Event.title, Event.starts_at, Hold.expires_at, Hold.seat_numbers)
        .join(Event, Event.id == Booking.event_id)
        .join(Hold, Hold.id == Booking.hold_id)
        .where(Booking.user_id == user_id)
        .order_by(Booking.created_at.desc())
    )
    return [
        BookingOut.model_validate(booking).model_copy(
            update={"event_title": event_title, "event_starts_at": event_starts_at, "expires_at": expires_at, "seat_numbers": seat_numbers}
        )
        for booking, event_title, event_starts_at, expires_at, seat_numbers in result.all()
    ]

