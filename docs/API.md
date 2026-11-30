# SeatFlow — API Specification

Base path: `/api`. All request/response bodies are JSON. `Content-Type: application/json`.

## Conventions

- **Authentication:** `Authorization: Bearer <access_token>` (JWT). Required on all mutating
  endpoints, `/api/auth/me`, `/api/me/holds`, `/api/me/bookings`, and individual hold/booking reads.
- **Idempotency:** `Idempotency-Key` header on `POST /api/holds/{hold_id}/confirm`. Scoped to the
  authenticated user. Same key + same request → original booking; same key + different request →
  `409 Conflict`.
- **Errors:** `400` validation, `401` unauthenticated, `403` forbidden, `404` not found,
  `409` conflict (insufficient inventory / idempotency mismatch / invalid transition), `422`
  unprocessable, `500` server error. Error body: `{"detail": {"code": "...", "message": "..."}}`.
- **Never trust a user ID sent by the frontend.** The server derives the user id from the JWT.

## Endpoints

### Authentication

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| POST | `/api/auth/register` | public | Register a new user (email unique, Argon2id hash). |
| POST | `/api/auth/login` | public | Validate credentials, return JWT access token. |
| GET  | `/api/auth/me` | any authenticated | Return current user profile (from JWT sub). |

### Events

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| POST | `/api/events` | ORGANIZER/ADMIN | Create an event (organizer_id set from JWT). |
| GET | `/api/events` | public | Browse published events with live availability. |
| GET | `/api/events/{event_id}` | public | Get a single event. |
| GET | `/api/events/{event_id}/availability` | public | Point-in-time availability snapshot. |
| PATCH | `/api/events/{event_id}` | organizer owner | Update own event. |
| DELETE | `/api/events/{event_id}` | organizer owner | Delete own event. |

### Holds

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| POST | `/api/events/{event_id}/holds` | authenticated | Create a temporary hold (1..N seats, TTL default 2 min). |
| GET | `/api/me/holds` | authenticated | List current user's holds. |
| GET | `/api/holds/{hold_id}` | owner | Read one of the authenticated user's holds; other owners receive 404. |
| DELETE | `/api/holds/{hold_id}` | owner | Cancel own hold. |

### Bookings

| Method | Endpoint | Roles | Description |
|---|---|---|---|
| POST | `/api/holds/{hold_id}/confirm` | owner (+Idempotency-Key) | Confirm a hold (idempotent). |
| GET | `/api/me/bookings` | authenticated | List current user's bookings. |
| GET | `/api/bookings/{booking_id}` | owner | Read one of the authenticated user's bookings; other owners receive 404. |
| DELETE | `/api/bookings/{booking_id}` | owner | Cancel own booking. |

### Health

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Application health. |
| GET | `/ready` | Readiness (database connectivity). |

## Schemas (summary)

**Register request:** `{ full_name?, email, password }` → **response:** `{ id, email, role, created_at }`. Public signup always assigns `USER`; organizer roles are provisioned server-side.
**Login request:** `{ email, password }` → **response:** `{ access_token, token_type }`
**Create event request:** `{ title, description?, capacity, starts_at?, ends_at? }`
→ **response:** event + `available` count.
**Availability response:** `{ event_id, capacity, active_holds, confirmed_bookings, available, occupied_seats }`.
**Create hold request:** `{ seat_numbers, quantity?, ttl_seconds? }` → **response:** hold `{ id,
event_id, user_id, quantity, seat_numbers, status, expires_at }`. `seat_numbers` must be unique and
currently available; the server validates the exact selection while holding the event inventory lock.
Legacy quantity-only clients are assigned the next available seat labels by the server.
**Confirm request:** (body may be empty or `{ quantity? }`) + `Idempotency-Key` header →
**response:** booking `{ id, hold_id, user_id, event_id, event_title, event_starts_at, quantity, seat_numbers, status, confirmed_at }`.
**Hold/booking list responses:** arrays of the respective objects.

## Validation errors

- `quantity <= 0` → 400/422 "quantity must be positive"
- `quantity > capacity` → 409 "quantity exceeds capacity"
- insufficient available inventory → 409 "insufficient inventory"
- a requested seat was claimed by another user → 409 `SEATS_UNAVAILABLE`; refresh availability and choose again
- hold not ACTIVE or not owned → 403/409 "cannot confirm/cancel this hold"
- idempotency key reused with different payload → 409 "idempotency key conflict"

## Authorization requirements

- Organizer endpoints: require `ORGANIZER`/`ADMIN` role and `events.organizer_id == current_user.id`.
- Hold/booking endpoints: require the resource's `user_id == current_user.id` (server-side check).
- `ADMIN` may act on any resource.
