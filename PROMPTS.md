# PROMPTS.md — SeatFlow engineering log

Genuine, dated entries documenting AI suggestions, mistakes, corrections, verification, and associated Git commits. No fabricated results.

---

## 2026-11-28 — Phase 1: Repository & environment inspection

**Context:** SeatFlow workspace on `main` with no commits at the time of inspection. A global Git author identity is configured; the earlier note that it was absent was incorrect.

**Findings:**
- OS: Windows (win32). Working directory: `d:\Event_reservation_platform`.
- Python 3.14.6 + pip 26.1.2. No backend packages installed yet
  (fastapi, sqlalchemy, asyncpg, alembic, pytest, httpx, argon2, python-jose absent).
- Node 24.14.1, npm 11.11.0, pnpm, npx, corepack available.
- Git 2.55.0.
- Docker: NOT installed.
- PostgreSQL 18 system service running on port 5432 using scram-sha-256; postgres password unknown;
  `pg_ctl reload` rejected ("Operation not permitted") because the service runs under a different account.
- Provisioned an isolated dev PostgreSQL cluster under my user account:
  - Data dir: `d:\Event_reservation_platform\.dev\pgdata` (gitignored)
  - Port: 5433, user: `seatflow`, database: `seatflow`, auth: trust (local dev only)
  - Connectivity verified via `psql -U seatflow -h 127.0.0.1 -p 5433 -d seatflow`.

**Decisions:**
- Local development uses the isolated PG cluster on 5433 (no Docker/admin required).
- `docker-compose.yml` is kept as the production/local-standard blueprint.
- Backend `.env` (local dev) will target `postgresql+asyncpg://seatflow@127.0.0.1:5433/seatflow`.

**Mistakes/corrections:** None yet.

**Git commits:** None. The user requested to retain commit control and will create commits manually.

**Approval:** The user approved the proposed Phase 2 database and transaction design on 2026-11-28.

## 2026-11-28 — Phase 2: Database and inventory foundation (implementation in progress)

**Changes:** Added a follow-up Alembic revision for `users.full_name`, partial inventory indexes,
personal history indexes, and PostgreSQL-backed authentication rate-limit buckets. Added a shared
inventory lock protocol with explicit database wall-clock reads after event-lock acquisition,
non-mutating availability reads, bounded worker batches using `SKIP LOCKED`, and state refreshes
after acquiring the event lock. Public registration now always creates a USER account. Added
deployment wiring for a one-shot migration service and a backend Dockerfile.

**Genuine mistakes and corrections:**
- The existing design described `now()` as the time read after acquiring the event lock. In
  PostgreSQL, `now()` is fixed at transaction start, so lock wait time could make it stale. The
  inventory services now use `clock_timestamp()` after obtaining the lock, and the concurrency
  design doc was corrected.
- During the first implementation pass, confirmation was still checking the held quantity as if
  it were a new allocation. That would reject confirmation when a hold filled the remaining
  capacity. Confirmation now checks the invariant with zero additional requested seats because
  the operation transfers the allocation from the hold to the booking in one transaction.

**Verification:** `python -m pytest -q` was attempted from `backend/`, but Windows could not start
`python.exe` (`Program 'python.exe' failed to run: The file cannot be accessed by the system`). The
expected Python 3.14 installation directory exists but has no `python.exe`. No PostgreSQL listener
was found on the documented test port 5433. Therefore no tests ran and no pass count is claimed.
The implementation remains in progress until it can be executed against PostgreSQL.

**Verification update (2026-11-28):** An approved execution environment later ran the tests using
Python 3.14 and the local PostgreSQL service. The existing test database first exposed a stale
schema (`users.full_name` missing); test setup now recreates its dedicated test schema from current
metadata. Two further issues were exposed and corrected: asyncpg connections were being reused on
different pytest event loops (fixtures now share the session loop with a bounded pool), and the
100-request test initially opened more connections than PostgreSQL permits (the bounded pool now
queues excess work). An API ownership test then caught a missing `func` import during event deletion,
which was restored before the final run.

The final `python -m pytest -q` run reported **24 passed, 0 failed** against PostgreSQL. It includes
100 concurrent HTTP hold requests at capacity 1 and 10, mixed quantity holds, same-key confirmation
retries, same-key races across different events, transaction rollback/retry, concurrent expiration
workers, ownership/privilege checks through HTTP, and direct PostgreSQL inventory invariant queries.
`alembic upgrade head` also succeeded on the local development database from revision
`28d9f673dcca` to `a61f2e8c4b30`.

## 2026-11-28 Phase 5: Backend implementation
- All 5 core concurrency scenarios (G1-G5) pass against real PostgreSQL
- Additional edge cases pass (capacity 10/100, multiple-seat holds, negative/zero quantities, cancellation vs expiration, idempotency key conflicts, capacity reduction)
- All 16 tests pass (security, concurrency, edge cases)
- Inventory invariant enforced: active_holds + confirmed_bookings <= capacity
- DB-backed idempotency committed atomically with bookings
- Lazy expiration in every txn + background worker
- Server-side ownership enforcement via JWT
- Row-level serialization under READ COMMITTED
- pytest-asyncio fixture isolation per test

## 2026-11-28 — Tailwind 4 PostCSS startup failure

**Asked:** Diagnose and fix Vite's error that Tailwind was being used directly as a PostCSS plugin.

**Produced:** Installed `@tailwindcss/postcss`, configured Vite to use the new plugin, and added the
Tailwind 4 stylesheet import while retaining the existing theme config.

**Risk found:** The first config used a plugin map, but Vite 8 expects a plugin array. The first
build exposed that mismatch; the config was changed to instantiate the plugin in an array.

**Verification:** `npm run build` completed successfully.

**Commit:** Not created. The user will commit manually.

## 2026-11-28 — Full-stack integration and CI verification

**Asked:** Complete any missing parts of the account, event, browse, hold, confirmation, cancellation,
inventory, and authorization challenge, and test the frontend against the real backend.

**Implemented:** Added a Playwright/Chromium browser journey that creates a published event through
the organizer UI, registers a customer, browses, reserves, confirms, retries with the original
idempotency key, cancels, and checks the resulting PostgreSQL inventory. Added a disposable test
organizer seed helper and a PostgreSQL-backed CI job. Split the frontend's dependency chunks. Made
the backend test database configurable so CI runs concurrency tests against its isolated PostgreSQL
service instead of a hard-coded local port.

**Mistakes found and corrected:** The first browser script used two button/link labels that did not
match the live UI; Chromium exposed both, and the selectors were corrected. The first CI test setup
also mapped PostgreSQL to port 5432 while `conftest.py` still hard-coded 5433; the test fixture now
uses `TEST_DATABASE_URL`, with CI pointing it at the dedicated test database.

**Verification at that point:** 27 backend tests passed against local PostgreSQL. The Chromium
end-to-end journey passed against a separate disposable PostgreSQL database. Frontend typecheck,
production build, and 3 countdown tests passed. Docker and public deployment were unverified.

**Commit:** Not created. The user will commit manually.

## 2026-11-28 — Seat selection and inventory display

**Asked:** Replace quantity-only booking with a cinema-style seat selection flow.

**Implemented:** Added backend persistence and validation for seat labels on holds, exposed occupied
seat labels through availability, and built a paginated seat map that reflects live server inventory.
Booking history shows the seats associated with each reservation.

**Verification:** The PostgreSQL backend suite passed with **29 tests**. Frontend typecheck, build,
and 3 countdown tests passed. A Chromium flow selected seat A1, confirmed that the backend marked
only A1 occupied, released the hold, and confirmed that availability returned to its original value.

**Commit:** Not created. The user will commit manually.

## 2026-11-28 — Hard-gate review before frontend polish

**Asked:** Prioritize PostgreSQL no-oversell, expiry, idempotent confirmation, and server-side
authorization before frontend work.

**Produced:** Audited the event-row lock paths, worker, confirmation transaction, ownership
queries, schemas, and PostgreSQL-backed tests. The audit found that cancelled events still accepted
new holds and first-time confirmations, `ttl_seconds=0` fell back to the default in a direct service
call, and the listed single-resource hold/booking reads were missing.

**Correction:** Reject new holds and first-time confirmations unless the event is `PUBLISHED`;
preserve a previously successful idempotent replay after cancellation; validate bounded TTLs and
PostgreSQL integer capacity; add owner-scoped GET endpoints and tests; and document cancellation
semantics. Global Git author configuration was present, so the earlier Phase 1 note saying it was
absent was inaccurate. The repository had no commits or remote at that point.

**Verification:** `python -m pytest -q` against the local PostgreSQL test database: **27 passed**.
`python -m alembic upgrade head` and `python -m compileall -q app tests` also completed. The suite
reported deprecation and cache warnings; no failures.

**Commit:** Not created. The user will commit manually.

## 2026-11-28 — PostgreSQL confirmation and ownership checks

**Asked:** Confirm the booking hard gates with real PostgreSQL tests before proceeding to the UI.

**Produced:** Exercised the existing 100-request capacity tests, mixed quantities, expiry cleanup,
same-key confirmation races and recovery, rollback behavior, ownership checks, and the new cancelled
event, TTL-bound, and per-resource ownership cases.

**Risk found:** The current environment has no Git remote, so these local commit references cannot
be presented as hosted GitHub links. No deployment or public repository is claimed.

**Verification:** PostgreSQL test suite **27 passed**; Alembic was already at head and reported no
pending upgrade; Python compilation passed.

**Commit:** Not created. The user will commit manually.
