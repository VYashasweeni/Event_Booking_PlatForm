from uuid import UUID
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.services.auth import get_current_user_id


async def get_db(session: Annotated[AsyncSession, Depends(get_session)]) -> AsyncSession:
    return session


async def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
) -> UUID:
    """Extract the authenticated user id from the Authorization: Bearer <jwt> header.

    The user id comes ONLY from the JWT `sub` — never from the client.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )
    token = authorization[len("Bearer "):]
    return await get_current_user_id(token)
