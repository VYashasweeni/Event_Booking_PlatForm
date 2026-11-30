from fastapi import APIRouter, Depends, HTTPException, status
from uuid import UUID

from app.schemas.auth import UserRegister, UserLogin, TokenOut, UserOut
from app.services.auth import register_user, authenticate_user
from app.api.deps import get_db, get_current_user
from app.db.session import AsyncSession

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(payload: UserRegister, db: AsyncSession = Depends(get_db)):
    # Public registration cannot grant organizer or admin privileges.
    return await register_user(payload.model_copy(update={"role": "USER"}), db)


@router.post("/login", response_model=TokenOut)
async def login(payload: UserLogin, db: AsyncSession = Depends(get_db)):
    return await authenticate_user(payload, db)


@router.get("/me", response_model=UserOut)
async def me(current_user: UUID = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    from app.repositories.user import UserRepository
    repo = UserRepository(db)
    user = await repo.get_by_id(current_user)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return UserOut.model_validate(user)
