# SeatFlow — Database Design

PostgreSQL 18. UUID primary keys, foreign keys, unique/check constraints, indexes, status enums
(as `TEXT CHECK (...)`), created/updated timestamps, expiration timestamps, ownership relationships.

## 4.1 Tables

```sql
-- gen_random_uuid() is built-in on PostgreSQL 13+

CREATE TABLE users (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name     TEXT NOT NULL DEFAULT '',
    email         TEXT NOT NULL UNIQUE,                 -- unique email (app lowercases before write)
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'USER'
                  CHECK (role IN ('USER','ORGANIZER','ADMIN')),
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE events (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organizer_id  UUID NOT NULL REFERENCES users(id),   -- ownership relationship
    title         TEXT NOT NULL,
    description   TEXT,
    capacity      INTEGER NOT NULL CHECK (capacity > 0), -- capacity must be positive
    starts_at     TIMESTAMPTZ,
    ends_at       TIMESTAMPTZ,
    status        TEXT NOT NULL DEFAULT 'DRAFT'
                  CHECK (status IN ('DRAFT','PUBLISHED','CANCELLED','ARCHIVED')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE holds (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id      UUID NOT NULL REFERENCES events(id),
    user_id       UUID NOT NULL REFERENCES users(id),   -- ownership relationship
    quantity      INTEGER NOT NULL CHECK (quantity > 0), -- hold quantity positive
    status        TEXT NOT NULL DEFAULT 'ACTIVE'
                  CHECK (status IN ('ACTIVE','CONFIRMED','CANCELLED','EXPIRED')),
    expires_at    TIMESTAMPTZ NOT NULL,                 -- hold TTL (default 2 minutes)
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE bookings (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    hold_id       UUID NOT NULL UNIQUE REFERENCES holds(id),  -- at most one booking per hold
    user_id       UUID NOT NULL REFERENCES users(id),         -- denormalized for dashboard queries
    event_id      UUID NOT NULL REFERENCES events(id),        -- denormalized for inventory queries
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    status        TEXT NOT NULL DEFAULT 'CONFIRMED'
                  CHECK (status IN ('CONFIRMED','CANCELLED')),
    confirmed_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    cancelled_at  TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
    -- A booking must reference its originating hold: bookings.hold_id NOT NULL FK holds(id).
    -- A hold can produce at most one booking: bookings.hold_id UNIQUE.
);

CREATE TABLE idempotency_records (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           UUID NOT NULL REFERENCES users(id),
    idempotency_key   TEXT NOT NULL,
    request_fingerprint TEXT NOT NULL,                  -- hash of method+path+body
    response_status_code INTEGER NOT NULL,
    response_body     JSONB NOT NULL,                   -- persisted booking result
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, idempotency_key)                   -- idempotency key unique per authenticated user
);

-- Public authentication endpoint rate limiting, shared by API replicas.
CREATE TABLE rate_limit_buckets (
    bucket_key   VARCHAR(64) NOT NULL,
    window_start TIMESTAMPTZ NOT NULL,
    request_count INTEGER NOT NULL CHECK (request_count > 0),
    PRIMARY KEY (bucket_key, window_start)
);
```

### Constraint rationale

| Constraint | Enforces |
|---|---|
| `users.email UNIQUE` | User email must be unique. |
| `events.capacity CHECK > 0` | Event capacity must be positive. |
| `holds.quantity CHECK > 0` | Hold quantity must be positive. |
| `bookings.hold_id UNIQUE` | A hold can produce at most one booking. |
| `bookings.hold_id NOT NULL FK holds(id)` | A booking must reference its originating hold. |
| `idempotency_records UNIQUE (user_id, idempotency_key)` | Idempotency key unique per authenticated user. |
| Status `CHECK` lists | Invalid state transitions prevented at the DB domain level; transitions themselves are guarded by business logic under the event lock. |

Terminal states (`CONFIRMED`, `CANCELLED`, `EXPIRED` for holds; `CANCELLED` for bookings) are
not transitioned back to `ACTIVE` by any service method.
