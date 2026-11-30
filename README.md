# SeatFlow

**A limited-capacity event booking platform built around trustworthy inventory.**

SeatFlow lets people discover events, place short-lived seat holds, confirm bookings, and manage
their reservations. Organizers can publish and maintain events. PostgreSQL is the source of truth
for seat allocation; the browser never decides whether a reservation can succeed.

## Product flows

- Register, sign in, and view an account profile.
- Discover published events and view current capacity and availability.
- Select exact seats from a live cinema-style map; holds and bookings retain their seat labels.
- Create, update, and manage events with an organizer account.
- Hold seats for a configurable period, then confirm or cancel the hold.
- Review personal holds and booking history, including cancelled and expired reservations.
- Cancel a confirmed booking and return its seats to inventory.

## Booking guarantees

SeatFlow calculates available inventory as:

```text
available = event capacity - active hold quantity - confirmed booking quantity
```

A hold counts only while its status is `ACTIVE` and its database expiry time is in the future. A
booking counts while its status is `CONFIRMED`.

Every inventory-changing operation locks the event row inside a PostgreSQL transaction. It reads
database wall time after acquiring that lock, expires due holds, recalculates inventory, validates
aggregate inventory and requested seat IDs, and commits the state change. This serializes competing
claims for the same event without relying on process-local locks or a cached inventory counter.
The availability endpoint reports occupied seat labels so the map can disable held or booked seats.

Confirmation requires an `Idempotency-Key`. The booking, hold transition, and stored response are
committed atomically. Retrying the same key and request returns the original booking. Reusing a key
for a different request returns a conflict. A unique database constraint also prevents multiple
bookings for one hold.

The API derives the user from a validated JWT. Private holds and bookings are filtered by that user
on the server; organizer event updates are restricted to the event owner.

For the transaction and lock details, see [Concurrency](docs/CONCURRENCY.md),
[Database](docs/DATABASE.md), and the [API reference](docs/API.md).

## Architecture

```mermaid
flowchart LR
    Browser[React and TypeScript frontend] -->|HTTP and JWT| API[FastAPI API]
    API -->|SQLAlchemy async| DB[(PostgreSQL)]
    Worker[Hold expiration worker] -->|Event-first row locks| DB
    API -->|Alembic migrations| DB
```

The repository is a modular monolith with separate frontend and backend applications:

| Path | Purpose |
| --- | --- |
| `frontend/` | React, TypeScript, Vite, Tailwind CSS, TanStack Query, and booking pages |
| `backend/app/api/` | FastAPI route handlers and request authentication |
| `backend/app/services/` | Booking, inventory, event, and authentication rules |
| `backend/app/repositories/` | SQLAlchemy persistence queries |
| `backend/app/models/` | PostgreSQL-backed entities and constraints |
| `backend/migrations/` | Alembic schema migrations |
| `backend/tests/` | PostgreSQL concurrency, authorization, and security tests |
| `docs/` | API, schema, concurrency, deployment, and testing notes |

## Technology

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS 4, React Router, TanStack Query,
  React Hook Form, Zod, Framer Motion, and Lucide React.
- **Backend:** Python 3.12+, FastAPI, Pydantic 2, SQLAlchemy 2 async, asyncpg, and Alembic.
- **Database:** PostgreSQL.
- **Verification:** Pytest, pytest-asyncio, and HTTPX.
- **Local orchestration:** Docker Compose.

## Run locally

### 1. Configure Supabase PostgreSQL

Create a Supabase project and copy its database password from Database Settings. Copy
`backend/.env.example` to `backend/.env` and replace `[YOUR-DATABASE-PASSWORD]` in `DATABASE_URL`.
URL-encode special characters in the password. The backend connects to
`db.htiqmwelaxtagjowblvn.supabase.co:5432/postgres` over SSL. Keep the database URL server-side.

For tests, configure `TEST_DATABASE_URL` to a separate Supabase project/database. The test fixture
drops and recreates its schema, so never point it at the application database.

### 2. Configure and start the backend

In PowerShell:

```powershell
cd backend
Copy-Item .env.example .env
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Start the expiration worker in a second backend terminal:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m app.workers.expiration_worker
```

The worker cleans up expired hold statuses in batches. Inventory availability is based on the
database expiry timestamp, so correctness does not depend on worker timing.

The API is available at `http://127.0.0.1:8000`. FastAPI's OpenAPI UI is at
`http://127.0.0.1:8000/docs`.

Public registration always creates a `USER`; it cannot grant organizer privileges. To provision a
local organizer account, run this from `backend/` after configuring the database:

```powershell
python -m app.cli.create_organizer
```

The command prompts for the account details and hashes the password with Argon2id. Run the same
command from a secured backend shell when provisioning production organizers.

### 3. Start the frontend

In a separate terminal:

```powershell
cd frontend
npm ci
npm run dev
```

The Vite development server is available at `http://localhost:5173` and proxies `/api` requests to
the local FastAPI server. Leave `VITE_API_URL` unset for local development. Set it to the deployed
API origin for a separately hosted frontend such as Vercel.

### Docker Compose

Compose runs Alembic migrations and starts the API, expiration worker, and Nginx-served frontend.
It uses Supabase for PostgreSQL. Copy the root environment example, set the database password and
JWT secret, then start it:

```powershell
Copy-Item .env.example .env
# Edit .env and set the database password and a unique JWT secret.
docker compose up --build
```

Open `http://localhost:5173` for the frontend and `http://localhost:8000/docs` for the API. The
frontend container proxies `/api` requests to FastAPI, keeping the Compose UI and API on one
origin. Docker Compose does not create or run a local PostgreSQL server.

## Configuration

Backend settings are documented in [`backend/.env.example`](backend/.env.example). Important values:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Supabase async PostgreSQL connection URL (server only) |
| `TEST_DATABASE_URL` | Isolated test database URL; tests recreate its schema |
| `JWT_SECRET` | Signing key; production requires a unique value of at least 32 characters |
| `CORS_ORIGINS` | Comma-separated allowed browser origins; production cannot use `*` |
| `HOLD_TTL_SECONDS` | Default hold lifetime (120 seconds by default) |
| `MAX_HOLD_TTL_SECONDS` | Maximum client-requested hold lifetime (3600 seconds by default) |
| `MAX_HOLD_QUANTITY` | Maximum seats allowed in one hold |
| `EXPIRATION_BATCH_SIZE` | Maximum expired holds processed in one worker batch |
| `EXPIRATION_POLL_SECONDS` | Delay between empty expiration-worker scans |

Never put database credentials or signing secrets in frontend environment variables.

## Tests and checks

Run the backend tests from `backend/` against a separate PostgreSQL test database (never the
application database):

```powershell
$env:TEST_DATABASE_URL = "postgresql+asyncpg://postgres:<encoded-test-password>@db.<test-project-ref>.supabase.co:5432/postgres?ssl=require"
python -m pytest -q
```

The concurrency tests create independent requests/sessions and verify inventory directly in
PostgreSQL. SQLite is not used as evidence for row-lock behavior.

Run frontend checks from `frontend/`:

```powershell
npm ci
npm run build
npm test
```

The build runs strict TypeScript checking before Vite produces production assets. Vitest and React
Testing Library cover the hold countdown's timing, expiry callback, and interval cleanup. The
Playwright full-stack journey uses Chromium, the real FastAPI server, and PostgreSQL.

**Latest recorded verification:** 29 backend tests passed against the local PostgreSQL test
database. The frontend strict typecheck, production build, and 3 countdown component tests passed.
A Chromium full-stack journey passed against PostgreSQL: organizer event creation, customer
registration, browsing, selecting and holding a seat, confirmation, same-key retry, booking
cancellation, and inventory reconciliation. The seat map was also checked in the running browser;
the selected seat became unavailable to the next request and returned to inventory after release.
Production dependencies are split into smaller chunks, with no chunk-size warning.

See [Testing](docs/TESTING.md) for the covered concurrency and authorization scenarios.

## Deployment status

The repository includes backend and worker Docker configuration, a migration service, and a CI
workflow. A public deployment URL has not been configured or verified. Production deployment still
requires a managed PostgreSQL database, backend and frontend hosting, environment secrets, and
explicit CORS origins. Vercel builds should set `VITE_API_URL` to the deployed API origin. See
[Deployment](docs/DEPLOYMENT.md) for the setup checklist.

## Project notes

`PROMPTS.md` records genuine AI-assisted implementation decisions and verification results. The
project roadmap and acceptance criteria are in [Product.md](docs/Product.md).
#   E v e n t _ B o o k i n g _ P l a t F o r m  
 
