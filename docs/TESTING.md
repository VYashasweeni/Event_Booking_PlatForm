# SeatFlow — Testing Strategy

Real PostgreSQL is used for all concurrency and integration tests (never SQLite/mocked DB). Point
`TEST_DATABASE_URL` at a separate disposable Supabase project/database; tests drop and recreate its
tables.

## Test layout

- `backend/tests/unit/` — services, repositories, schema validation (fast, real DB).
- `backend/tests/concurrency/` — concurrency scenarios G1–G5 + additional cases (real DB).
- `backend/tests/security/` — authorization, password hashing, JWT, ownership checks.
- `frontend/src/components/holds/hold-countdown.test.tsx` — countdown and expiry component tests.
- `frontend/e2e/full_stack.py` — Chromium journey through React, FastAPI, and disposable PostgreSQL.

## Concurrency scenarios (verified against PostgreSQL after each run)

**G1 — Capacity 1, 100 concurrent users, one seat each → exactly one hold succeeds.**
**G2 — A hold expires and its inventory becomes available without waiting for the sweeper.**
**G3 — 50 simultaneous confirmation retries, same idempotency key → exactly one booking exists.**
**G4 — User A cannot confirm or cancel User B's hold or booking.**
**G5 — Inventory reconciliation is exact (`active_holds + confirmed_bookings == capacity - available`).**

### Additional cases
- Capacity 10, 100 concurrent users.
- Multiple-seat holds.
- Negative and zero quantities → rejected.
- Quantity exceeding capacity → rejected.
- Cancellation vs. expiration (inventory released in both).
- Repeated cancellation → idempotent, no error on already-cancelled.
- Reused idempotency key with different payload → 409.
- Capacity reduction below allocated inventory → 409 on PATCH.
- Database transaction failure → rollback, no partial state.
- Client timeout after successful commit → retry returns original booking (idempotency).

## Invariant verification query (run directly in PostgreSQL after each scenario)

```sql
SELECT e.id, e.capacity,
       COALESCE(h.active_holds,0) AS active_holds,
       COALESCE(b.confirmed_bookings,0) AS confirmed_bookings,
       e.capacity - COALESCE(h.active_holds,0) - COALESCE(b.confirmed_bookings,0) AS available
FROM events e
LEFT JOIN (
  SELECT event_id, SUM(quantity) AS active_holds
  FROM holds WHERE status='ACTIVE' GROUP BY event_id
) h ON h.event_id = e.id
LEFT JOIN (
  SELECT event_id, SUM(quantity) AS confirmed_bookings
  FROM bookings WHERE status='CONFIRMED' GROUP BY event_id
) b ON b.event_id = e.id
WHERE e.id = :event_id;
```

Assert `available >= 0` and `active_holds + confirmed_bookings <= capacity`.

## How to run

```
# from backend/; use a separate test project, never the application database
$env:TEST_DATABASE_URL="postgresql+asyncpg://postgres:<encoded-password>@db.<test-project-ref>.supabase.co:5432/postgres?ssl=require"
$env:DATABASE_URL=$env:TEST_DATABASE_URL
alembic upgrade head
python -m pytest
```

Concurrency tests launch many asyncio/threaded clients against the same event and assert the
invariant query result directly in PostgreSQL.

## Full-stack browser journey

Run this against a **disposable PostgreSQL database**. The browser script creates a temporary
organizer, customer, event, hold, and booking, then deletes only the records it created. Set
`DATABASE_URL` to the same database for the API and seed command, and set
`SEATFLOW_E2E_DATABASE_URL` to that database for cleanup.

1. Install Playwright's Python package and Chromium: `python -m pip install playwright` and
   `python -m playwright install chromium`.
2. Run Alembic migrations against the disposable database.
3. Set `SEATFLOW_E2E_ORGANIZER_EMAIL` and `SEATFLOW_E2E_ORGANIZER_PASSWORD`, then run
   `python tests/e2e_seed.py` from `backend/` to provision the temporary organizer.
4. Start FastAPI and the Vite development server, with the API on port 8000 and frontend on port
   5173.
5. From `frontend/`, run `python e2e/full_stack.py` with `SEATFLOW_E2E_DATABASE_URL` and the
   organizer credentials set.

The journey creates an event in the organizer UI, registers a customer, browses server availability,
places a hold, confirms it, retries confirmation with the captured original idempotency key, cancels
the booking, and verifies PostgreSQL-backed inventory returned to capacity. CI runs this journey
in Chromium against its own PostgreSQL service.
