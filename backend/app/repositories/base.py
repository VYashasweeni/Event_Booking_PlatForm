from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError

from app.db.session import Base


class BaseRepository:
    def __init__(self, session: AsyncSession, model: type[Base]):
        self.session = session
        self.model = model
