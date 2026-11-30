"""Background expiration worker.

Expired holds are released lazily inside every inventory transaction, so inventory stays
correct even if the worker is delayed. This worker is cleanup-only — it sweeps stale holds
that haven't been touched by any inventory operation.

It is idempotent and safe to run repeatedly: EXPIRED rows no longer match status='ACTIVE',
so re-running is a no-op for already-expired holds. Inventory is computed from ACTIVE holds
only, so there is no counter to release twice — no double-release risk.
"""

import asyncio
import logging
import signal
from sqlalchemy import text

from app.core.config import settings
from app.db.session import async_session_maker
from app.db.session import engine
from app.core.logging import configure_logging

configure_logging()
logger = logging.getLogger("seatflow.worker")


async def expire_batch(session) -> int:
    """Lock one event, then expire a bounded hold batch in global lock order."""
    event_id = await session.scalar(text("""
        SELECT e.id
        FROM events AS e
        WHERE EXISTS (
            SELECT 1 FROM holds AS h
            WHERE h.event_id = e.id
              AND h.status = 'ACTIVE'
              AND h.expires_at <= clock_timestamp()
        )
        ORDER BY e.id
        LIMIT 1
        FOR UPDATE SKIP LOCKED
    """))
    if event_id is None:
        return 0

    result = await session.execute(text("""
        WITH due AS (
            SELECT id FROM holds
            WHERE event_id = :event_id
              AND status = 'ACTIVE'
              AND expires_at <= clock_timestamp()
            ORDER BY expires_at
            LIMIT :batch_size
            FOR UPDATE SKIP LOCKED
        )
        UPDATE holds AS h
        SET status = 'EXPIRED', updated_at = clock_timestamp()
        FROM due WHERE h.id = due.id
        RETURNING h.id
    """), {
        "event_id": event_id,
        "batch_size": settings.EXPIRATION_BATCH_SIZE,
    })
    count = len(result.scalars().all())
    if count:
        logger.info("Expired %d holds", count)
    return count


async def run_worker(stop_event: asyncio.Event | None = None):
    """Main worker loop. Processes batches until stop_event is set."""
    stop = stop_event or asyncio.Event()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            asyncio.get_running_loop().add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError):
            pass  # signal handlers not supported on all platforms

    logger.info("Expiration worker starting (batch=%d, poll=%ds)",
                settings.EXPIRATION_BATCH_SIZE, settings.EXPIRATION_POLL_SECONDS)

    while not stop.is_set():
        try:
            async with async_session_maker() as session:
                async with session.begin():
                    count = await expire_batch(session)
            if count == 0:
                # Nothing expired; sleep before next poll
                await asyncio.wait_for(stop.wait(), timeout=settings.EXPIRATION_POLL_SECONDS)
        except asyncio.TimeoutError:
            continue
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Worker loop error: %s", exc)
            await asyncio.sleep(settings.EXPIRATION_POLL_SECONDS)

    logger.info("Expiration worker stopped")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run_worker())
