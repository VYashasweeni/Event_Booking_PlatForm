# SeatFlow — System Architecture

> Principal Software Architect / Staff Backend / Database / Distributed Systems view.
> Correctness under concurrency is the primary objective.

## 1. High-level system architecture

SeatFlow is a clean monorepo (no unnecessary microservices). The database is the single
authoritative source of truth; all inventory decisions are made inside PostgreSQL
transactions using event-level row locking.

```
seatflow/
  frontend/          React + TS + Vite + Tailwind + shadcn/ui + Framer Motion
                     + TanStack Query + React Hook Form + Zod   -> Vercel
  backend/           FastAPI + SQLAlchemy 2.0 async + asyncpg + Alembic  -> Render/Railway
  docs/              design documents
```

### Tier responsibilities

| Tier | Responsibility |
|---|---|
| Client (browser / Vercel) | Presentation only. Holds **no** inventory state, no secrets. Never trusted for authorization or user identity. |
| API (FastAPI) | Thin, stateless HTTP layer. Authenticates JWT, validates input (Pydantic v2), enforces server-side authorization, delegates to domain services. Scales horizontally. |
| Domain services | Pure business logic (hold creation, confirmation, cancellation, inventory math). Independent of HTTP and raw SQL where possible. |
| Repositories | SQLAlchemy async-session operations. **Every** inventory mutation goes through the shared transaction protocol. |
| PostgreSQL | Authoritative store for users, events, holds, bookings, idempotency records. Inventory is **computed**, never stored in a mutable counter column. |
| Background expiration worker | Standalone asyncio process that expires stale holds. Cleanup only — never the sole inventory-release mechanism. |
| Redis | Optional (rate limiting / caching). Never the authoritative inventory store. |

### Five guarantees

1. **No overselling:** `active_holds + confirmed_bookings <= capacity` enforced inside a transaction that holds the event row lock.
2. **Automatic hold expiration:** lazy (in every inventory transaction) + background worker.
3. **Idempotent confirmation:** database-backed, committed atomically with the booking.
4. **Server-side ownership enforcement:** user id comes from the JWT only.
5. **Exact inventory reconciliation:** computed from ACTIVE holds + CONFIRMED bookings.

## 2. Frontend ↔ Backend communication diagram

```
Browser (Vercel)
   | HTTPS / JSON
   v
+----------+   Authorization: Bearer <JWT>   +---------------------+
| FastAPI  |<--------------------------------|  Idempotency-Key    |
| (API)    |   (sub = user id, source of truth)| header (confirm)   |
+----------+                                 +---------------------+
   |                                                  ^
   | SQL (asyncpg, SQLAlchemy 2.0)                    |
   v                                                  |
+---------------------+                               |
|   PostgreSQL        |                               |
| (authoritative)     |                               |
| SELECT ... FOR UPDATE|-------------------------------+
| row-level locking   |                               |
+---------------------+                               |
        ^                                             |
        |                                             |
        | periodic expiry batch using PostgreSQL clock_timestamp()|
        +------------- Background expiration worker --+
```

- TanStack Query manages server state (events, availability, my holds/bookings).
- Mutations (hold / confirm / cancel) via React Hook Form + Zod validation; optimistic UI only where safe, with rollback on error.
- Every mutating endpoint requires `Authorization: Bearer <token>`. The JWT `sub` is the server source of truth for the current user.

## 3. Database ER diagram (text)

```
users 1 ━━━━━━━━━┓ holds *        (a user holds many seats)
users 1 ━━━━━━━━━┓ bookings *
events 1 ━━━━━━━┓ holds *
events 1 ━━━━━━━┓ bookings *
holds   1 ━━━━━┓ bookings 0..1    (a hold produces at most one booking)
users 1 ━━━━━━━┓ idempotency_records *
```

Full column definitions: docs/DATABASE.md.
## 4. Database schema & constraints

See docs/DATABASE.md (DDL, indexes, check constraints, availability formula).

## 5. API specification

See docs/API.md (endpoints, schemas, status codes, authorization).

## 6. Transaction boundary diagrams

Every inventory-changing endpoint (create hold, confirm hold, cancel hold, cancel booking)
follows the **identical** protocol:

```
BEGIN
  SELECT * FROM events WHERE id = :event_id FOR UPDATE   -- serialize on event row
  SELECT clock_timestamp()                               -- DB wall time after acquiring lock
  UPDATE holds SET status='EXPIRED', updated_at=:db_time
    WHERE event_id=:event_id AND status='ACTIVE' AND expires_at <= :db_time -- lazy expiry
  active_holds   = SUM(quantity) FROM holds WHERE event_id=? AND status='ACTIVE' AND expires_at > :db_time
  confirmed_book = SUM(quantity) FROM bookings WHERE event_id=? AND status='CONFIRMED'
  available = capacity - active_holds - confirmed_book
  IF requested_qty > available: ROLLBACK / raise 409 (insufficient inventory)
  apply the mutation (insert hold / flip hold ACTIVE->CONFIRMED / cancel)
  [confirmation only] INSERT idempotency record (fingerprint, response body, status)
COMMIT
```

**Lock order: Event → Hold → Booking/idempotency records.** Always lock the event first and
never take locks in a different order → deadlock-free. No inventory-changing endpoint bypasses
this protocol.

### Why READ COMMITTED is safe here

PostgreSQL `READ COMMITTED` gives each statement a fresh snapshot, but the *serialization* for
inventory comes from the explicit `SELECT ... FOR UPDATE` on the event row, not from snapshot
isolation. Because every inventory-changing transaction acquires the same event-row lock before
reading counts and writing, two transactions cannot both observe `available >= qty` and both
commit — the second blocks on the event lock until the first commits, then re-reads the counts
under READ COMMITTED and sees the reduced availability. Phantom holds on *other* events are
irrelevant because the lock and counts are scoped to one `event_id`. This is the classic
"row-level serialization" pattern: cheap (READ COMMITTED) yet correct for the inventory
invariant.

### Unique-constraint conflicts & retries

`idempotency_records` has `UNIQUE (user_id, idempotency_key)`. Because confirmations for the
same hold are serialized on the event lock, the second concurrent identical confirmation runs
*after* the first commits, sees the idempotency record, and returns the original booking — no
conflict is expected in practice.
As belt-and-suspenders, an insert `unique_violation` is caught: the transaction re-reads the
existing idempotency record and returns the stored result (matching fingerprint) or HTTP 409
(different fingerprint).
Client retry after a successful commit but lost HTTP response: same key + same payload returns
the stored booking (200); same key + different payload returns 409.

## 7. Hold lifecycle state machine

```
                    confirm                    cancel                   expire
              (expires_at <= clock_timestamp())
ACTIVE ----------------------> CONFIRMED (terminal)
   \                                                    (terminal)
    \------------------> CANCELLED (terminal)
     \----------------------------------> EXPIRED (terminal)
```

- `CONFIRMED`, `CANCELLED`, `EXPIRED` are **terminal** — no transition back to `ACTIVE`.
- A hold stops counting against availability the instant `expires_at <= clock_timestamp()`. This is
  enforced by lazy expiry in every inventory transaction and by the background worker, so it
  remains true even when the worker is delayed.

## 8. Booking lifecycle state machine

```
CONFIRMED ----------------------> CANCELLED (terminal)
```

- A booking is born `CONFIRMED` (created only via hold confirmation).
- `CANCELLED` is terminal.

## 9. Idempotency workflow

Client sends `Idempotency-Key` on `POST /api/holds/{hold_id}/confirm`.

```
1. Authenticate (user id from JWT only).
2. Begin inventory txn; lock event row.
3. Look up idempotency_records (user_id, key).
   a. Found + fingerprint matches  -> return stored booking (200); no new work.
   b. Found + fingerprint differs  -> 409 Conflict.
   c. Not found                    -> proceed.
4. Verify hold is ACTIVE and owned by user; check inventory.
5. Transition hold ACTIVE -> CONFIRMED; insert booking (CONFIRMED);
   insert idempotency_record (fingerprint, response body, status code).
6. COMMIT — booking + idempotency record are atomic.
7. Concurrent identical requests: serialized on the event lock; the 2nd sees the
   idempotency record and returns the original booking.
   Different key on the same hold: hold is already CONFIRMED -> 409
   (at most one booking per hold, enforced by bookings.hold_id UNIQUE).
```

## 10. Authorization design

- **Authentication:** Argon2id password hash; JWT access token; `sub` = user id.
- `get_current_user` dependency extracts the user id from the JWT only. **Never trust a user id
  sent by the frontend.**
- Roles: `USER` / `ORGANIZER` / `ADMIN`.
- Organizer may create/manage only `events.organizer_id == user.id`.
- User may hold/cancel/confirm only `holds.user_id == user.id` and `bookings.user_id == user.id`.
- Authorization is enforced in domain services (server-side), never in frontend UI visibility.
- No hidden frontend buttons are relied upon for authorization.

## 11. Background expiration strategy

- Worker loop locks one eligible event with `FOR UPDATE SKIP LOCKED`, then claims at most a
  configured batch of its holds, preserving Event -> Hold ordering. It commits each batch, then
  sleeps when no rows are due.
- Idempotent and safe to repeat: `EXPIRED` rows no longer match `status='ACTIVE'`, so re-running
  is a no-op for already-expired holds.
- Lazy expiry inside every inventory transaction guarantees correctness even if the worker is
  delayed; the worker is cleanup only.
- Batch processing with bounded row counts avoids long locks; safe repeated execution protects
  against double inventory release (inventory is computed from ACTIVE holds only, so there is
  no separate counter to release twice).

## 12. Deployment architecture

- Frontend: Vercel.
- Backend: Render or Railway (stateless; horizontal scaling safe because locking is in PostgreSQL).
- Database: Managed PostgreSQL.
- Redis: optional, non-authoritative.
- Worker: separate backend process running the expiration loop.
- `docker-compose.yml` documents the service layout.

## 13. Failure recovery strategy

- All mutations run inside transactions; on error the full transaction rolls back (no partial
  state).
- Idempotency absorbs client retries after a successful commit but a lost HTTP response.
- The expiration worker is idempotent; a crash mid-batch leaves either a committed or rolled-back
  batch, and the next run resumes.
- READ COMMITTED + event-row serialization means no lost updates under concurrency.

## 14. Alternatives considered

| Decision | Alternatives considered | Selected approach | Why |
|---|---|---|---|
| Inventory source of truth | Redis counter; denormalized `remaining_seats` column | Computed `capacity - ACTIVE holds - CONFIRMED bookings` | Redis can drift/lose data; counter columns risk double-release and drift. Computed inventory is exactly consistent and double-release-free. |
| Concurrency control | Serializable isolation; application mutex; Redis lock | `SELECT ... FOR UPDATE` on event row under READ COMMITTED | Serializable is expensive; app/Redis locks don't survive multiple replicas and aren't the DB source of truth. Row-level serialization is simple, correct, and replica-friendly. |
| Expiration | Worker-only; TTL index; app-side timers | Lazy expiry in txn + background worker | Worker-only risks stale inventory during delays; TTL indexes run no custom logic; app timers don't scale. Combination is correct and responsive. |
| Idempotency | In-memory cache; Redis; header-only | DB-backed record committed atomically with booking | In-memory/Redis are not authoritative across replicas/restarts. DB record + booking in one transaction is correct under concurrency. |
| Service layout | Microservices per domain | Clean monorepo, single database | Avoids distributed transactions and operational complexity; single DB locking handles concurrency. |

