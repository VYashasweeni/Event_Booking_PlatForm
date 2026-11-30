from fastapi import APIRouter, Depends, HTTPException, status
from uuid import UUID

from app.schemas.hold import HoldCreate, HoldOut
from app.services.reservation import create_hold, cancel_hold, get_user_hold
from app.api.deps import get_db, get_current_user
from app.db.session import AsyncSession

router = APIRouter(prefix="/events", tags=["holds"])
cancel_router = APIRouter(prefix="/holds", tags=["holds"])


@cancel_router.get("/{hold_id}", response_model=HoldOut)
async def get_hold_endpoint(
    hold_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UUID = Depends(get_current_user),
):
    return await get_user_hold(db, hold_id, current_user)


@router.post("/{event_id}/holds", response_model=HoldOut, status_code=status.HTTP_201_CREATED)
async def create_hold_endpoint(
    event_id: UUID,
    payload: HoldCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UUID = Depends(get_current_user),
):
    return await create_hold(
        event_id=event_id,
        user_id=current_user,
        quantity=payload.quantity,
        ttl_seconds=payload.ttl_seconds,
        session=db,
        seat_numbers=payload.seat_numbers,
    )


@cancel_router.delete("/{hold_id}", response_model=HoldOut)
async def cancel_hold_endpoint(
    hold_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UUID = Depends(get_current_user),
):
    return await cancel_hold(hold_id=hold_id, user_id=current_user, session=db)
