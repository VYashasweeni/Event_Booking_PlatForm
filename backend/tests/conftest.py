import os
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

# Force an explicitly configured test database before any app modules are imported.
# Tests require a separate database because the session fixture drops and recreates its schema.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:[YOUR-TEST-DATABASE-PASSWORD]@db.YOUR-TEST-PROJECT-REF.supabase.co:5432/postgres?ssl=require",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["TEST_DATABASE_URL"] = TEST_DATABASE_URL

from app.core.config import settings  # noqa: E402
from app.db.session import Base  # noqa: E402
import app.models.rate_limit  # noqa: E402,F401
import app.db.session as db_session_mod  # noqa: E402
import app.services.reservation as reservation_mod  # noqa: E402

test_engine = create_async_engine(
    TEST_DATABASE_URL, echo=False, pool_size=20, max_overflow=10
)
TestSessionLocal = async_sessionmaker(
    test_engine, class_=AsyncSession, expire_on_commit=False
)


@pytest_asyncio.fixture(scope="session", loop_scope="session", autouse=True)
async def setup_test_db():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await test_engine.dispose()


TABLES = [
    "rate_limit_buckets",
    "bookings",
    "idempotency_records",
    "holds",
    "events",
    "users",
]


@pytest_asyncio.fixture(loop_scope="session")
async def session():
    async with TestSessionLocal() as session:
        yield session


@pytest_asyncio.fixture(loop_scope="session")
async def clean_db(session):
    yield
    # Truncate all tables after each test for isolation
    for table in TABLES:
        await session.execute(text(f'TRUNCATE TABLE "{table}" RESTART IDENTITY CASCADE'))
    await session.commit()


@pytest.fixture(autouse=True)
def patch_sessionmakers(monkeypatch):
    monkeypatch.setattr(db_session_mod, "async_session_maker", TestSessionLocal)
    monkeypatch.setattr(reservation_mod, "async_session_maker", TestSessionLocal)
