from fastapi import APIRouter, Depends, HTTPException, status, Header
from uuid import UUID

from app.schemas.booking import BookingOut
from app.services.reservation import confirm_hold, cancel_booking, get_user_booking
from app.api.deps import get_db, get_current_user
from app.db.session import AsyncSession

router = APIRouter(prefix="/holds", tags=["bookings"])
booking_router = APIRouter(prefix="/bookings", tags=["bookings"])


@booking_router.get("/{booking_id}", response_model=BookingOut)
async def get_booking_endpoint(
    booking_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UUID = Depends(get_current_user),
):
    return await get_user_booking(db, booking_id, current_user)


@router.post("/{hold_id}/confirm", response_model=BookingOut)
async def confirm_hold_endpoint(
    hold_id: UUID,
    idempotency_key: str = Header(min_length=1, max_length=255, alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
    current_user: UUID = Depends(get_current_user),
):
    # Build a request fingerprint from method + path + body (body handled at route level via schema)
    # Here we use a simple fingerprint: hold_id + user_id (confirm body is empty by design)
    fingerprint = f"confirm:{hold_id}:{current_user}"
    return await confirm_hold(
        hold_id=hold_id,
        user_id=current_user,
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        session=db,
    )


@booking_router.delete("/{booking_id}", response_model=BookingOut)
async def cancel_booking_endpoint(
    booking_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UUID = Depends(get_current_user),
):
    return await cancel_booking(booking_id=booking_id, user_id=current_user, session=db)
