# SeatFlow

SeatFlow is an event discovery and seat reservation platform. Attendees can browse events, place
temporary holds on seats, confirm bookings, and manage their reservations. Organizers can create
and manage events. PostgreSQL is the source of truth for inventory and booking state.

## Features

- Event discovery with current availability.
- Seat selection and time-limited holds.
- Booking confirmation, cancellation, and idempotent retries.
- JWT-based authentication and user-specific reservations.
- Organizer event management.
- Background cleanup of expired holds.

## Technology

| Area | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query |
| Backend | Python 3.12+, FastAPI, Pydantic, SQLAlchemy async, asyncpg |
| Database | PostgreSQL, managed with Alembic migrations |
| Tests | Pytest, pytest-asyncio, HTTPX, Vitest |
| Hosting | Vercel (frontend), Render (API and worker) |

## Repository layout

| Path | Description |
| --- | --- |
| `frontend/` | React web application |
| `backend/app/api/` | FastAPI routes |
| `backend/app/services/` | Authentication, event, inventory, and reservation logic |
| `backend/app/repositories/` | Database access |
| `backend/migrations/` | Alembic migrations |
| `backend/tests/` | Backend tests |
| `docs/` | API, database, testing, and deployment documentation |

## Local development

### Requirements

- Python 3.12 or newer
- Node.js 24 and npm
- PostgreSQL (Supabase PostgreSQL can be used)

### Configure the backend

Create `backend/.env` locally and set the values below. Do not commit environment files or put
secrets in this README.

```dotenv
DATABASE_URL=postgresql+asyncpg://<user>:<encoded-password>@<database-host>:<port>/postgres?ssl=require
JWT_SECRET=<local-development-secret>
ENVIRONMENT=development
CORS_ORIGINS=http://localhost:5173
```

For backend tests, set `TEST_DATABASE_URL` to a separate disposable database. Test fixtures can
drop and recreate its schema; never point it at production data.

Install dependencies and initialize the database from `backend/`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

The API is available at `http://localhost:8000`; interactive API documentation is at
`http://localhost:8000/docs`. Run the expiration worker in a separate terminal:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m app.workers.expiration_worker
```

### Run the frontend

In another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

The Vite development server runs at `http://localhost:5173` and proxies API requests to the local
backend. For local development, leave `VITE_API_URL` unset unless you intentionally want the
browser to call the backend directly.

### Run tests

Run backend tests from `backend/` with `TEST_DATABASE_URL` set to the disposable test database:

```powershell
python -m pytest -q
```

Run frontend checks from `frontend/`:

```powershell
npm ci
npm run build
npm test
```

## Production deployment

Environment files, including `.env.example` files, are intentionally excluded from this repository.
Set deployment values in the hosting providers' environment settings instead.

### Vercel frontend

- Root directory: `frontend`
- Install command: `npm ci`
- Build command: `npm run build`
- Output directory: `dist`
- Production variable: `VITE_API_URL=https://<your-render-service>.onrender.com`

Vite embeds `VITE_` variables at build time. Redeploy after changing them. Only public configuration
belongs in Vercel; never put database URLs, JWT secrets, or private credentials in frontend variables.

### Render backend

- Root directory: `backend`
- Runtime: Python 3.12
- Build command: `pip install .`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check path: `/health`
- Database readiness endpoint: `/ready`

Configure these backend variables in Render:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Production PostgreSQL URL using the `postgresql+asyncpg` driver and provider-required SSL |
| `JWT_SECRET` | Unique, randomly generated secret of at least 32 characters |
| `ENVIRONMENT` | Set to `production` |
| `LOG_LEVEL` | For example, `info` |
| `CORS_ORIGINS` | Exact comma-separated frontend origins, without trailing slashes |

Use the connection details from the database provider. For Supabase, select a connection method
reachable from Render; the Session Pooler is an option for IPv4-only networks. Keep credentials
server-side and URL-encode reserved characters in passwords.

Run `alembic upgrade head` as a reviewed pre-deploy/release step before serving traffic. Do not use
test databases or reset production data. If deploying the expiration worker separately, configure
it with the same production database and required worker settings.

Verify `/health` and `/ready` after deployment. A successful health response confirms the API process
is responding; readiness confirms the database can be reached. Then test registration, login,
event browsing, reservation, confirmation, and cancellation against the deployed services.

## Additional documentation

- [API reference](docs/API.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Database design](docs/DATABASE.md)
- [Concurrency model](docs/CONCURRENCY.md)
- [Testing guide](docs/TESTING.md)
- [Deployment guide](docs/DEPLOYMENT.md)
