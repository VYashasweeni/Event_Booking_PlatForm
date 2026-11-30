from fastapi import APIRouter, Depends, status
from uuid import UUID

from app.schemas.hold import HoldOut
from app.schemas.booking import BookingOut
from app.services.reservation import list_user_holds, list_user_bookings
from app.api.deps import get_db, get_current_user
from app.db.session import AsyncSession

router = APIRouter(prefix="/me", tags=["me"])


@router.get("/holds", response_model=list[HoldOut])
async def my_holds(
    db: AsyncSession = Depends(get_db),
    current_user: UUID = Depends(get_current_user),
):
    return await list_user_holds(db, current_user)


@router.get("/bookings", response_model=list[BookingOut])
async def my_bookings(
    db: AsyncSession = Depends(get_db),
    current_user: UUID = Depends(get_current_user),
):
    return await list_user_bookings(db, current_user)
