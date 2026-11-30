from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_session
from app.repositories.user import UserRepository
from app.utils.security import (
    _DUMMY_PASSWORD_HASH,
    create_access_token,
    hash_password,
    verify_password,
)
from app.schemas.auth import UserRegister, UserLogin, TokenOut, UserOut


async def register_user(payload: UserRegister, session: AsyncSession | None = None) -> UserOut:
    if session is not None:
        return await _register_user(session, payload)
    async for owned_session in get_session():
        return await _register_user(owned_session, payload)


async def _register_user(session: AsyncSession, payload: UserRegister) -> UserOut:
    repo = UserRepository(session)
    existing = await repo.get_by_email(payload.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_ALREADY_REGISTERED", "message": "Email is already registered."},
        )
    user = await repo.create(
        full_name=payload.full_name.strip(),
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    await session.commit()
    return UserOut.model_validate(user)


async def authenticate_user(payload: UserLogin, session: AsyncSession | None = None) -> TokenOut:
    if session is not None:
        return await _authenticate_user(session, payload)
    async for owned_session in get_session():
        return await _authenticate_user(owned_session, payload)


async def _authenticate_user(session: AsyncSession, payload: UserLogin) -> TokenOut:
    repo = UserRepository(session)
    user = await repo.get_by_email(payload.email)
    password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
    valid_password = verify_password(payload.password, password_hash)
    if not user or not user.is_active or not valid_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."},
        )
    return TokenOut(access_token=create_access_token(user.id))


async def get_current_user_id(token: str) -> UUID:
    """Extract and validate the current user id from a JWT. Never trust client-supplied ids."""
    from app.utils.security import decode_access_token

    user_id = decode_access_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    return user_id
