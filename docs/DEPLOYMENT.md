# SeatFlow — Deployment

## Local development (this machine — no Docker)

PostgreSQL 18 dev cluster is provisioned at `d:\Event_reservation_platform\.dev\pgdata` on port
5433, user `seatflow`, database `seatflow` (trust auth).

1. Create a Python venv and install backend dependencies:
   ```
   cd backend
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   ```
2. Copy `backend/.env.example` to `backend/.env` and set `DATABASE_URL` to
   `postgresql+asyncpg://seatflow@127.0.0.1:5433/seatflow`.
3. Run migrations: `alembic upgrade head`.
4. Start the API: `uvicorn app.main:app --reload --port 8000`.
5. Start the expiration worker (separate process): `python -m app.workers.expiration_worker`.
6. Frontend: `cd frontend && npm install && npm run dev` (Vite), then deploy to Vercel.

## Production

- Frontend: Vercel.
- Backend: Render or Railway (stateless; multiple replicas safe because locking is in PostgreSQL).
- Database: Managed PostgreSQL.
- Redis: optional (rate limiting / caching), never authoritative.
- Worker: separate backend process running `app.workers.expiration_worker`.
- `docker-compose.yml` starts PostgreSQL, runs Alembic once, then starts the API, expiration worker,
  and Nginx-served frontend. The frontend proxies `/api` to the backend on the Compose network.
- Docker is not installed in the development environment, so this Compose topology has not been
  run or verified locally.
- Vercel builds must set `VITE_API_URL` to the deployed API origin. Configure the backend CORS
  allowlist to include the deployed frontend origin.
- Authentication rate limits are shared across API replicas through PostgreSQL.
- Before `docker compose up`, set `POSTGRES_PASSWORD`, a Compose-network `DATABASE_URL`, a unique
  `JWT_SECRET` with at least 32 characters, and explicit `CORS_ORIGINS`.

## Public release checklist

This repository is prepared for deployment, but no public URL is configured or verified. Complete
these steps in the hosting accounts before describing the application as publicly deployed:

1. Create a managed PostgreSQL database and set the backend `DATABASE_URL` using the provider's
   internal connection URL. Keep credentials in the backend host's secret settings.
2. Create an API service from `backend/Dockerfile`. Set `JWT_SECRET` to a newly generated value of
   at least 32 characters, `ENVIRONMENT=production`, `LOG_LEVEL=info`, and
   `CORS_ORIGINS` to the exact frontend origin. Set the service health check to `/ready`.
3. Configure the API service's release/pre-deploy command as `alembic upgrade head`, then start it
   with `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
4. Create a separate worker service from `backend/Dockerfile` with command
   `python -m app.workers.expiration_worker`. Give it the same database URL and expiration worker
   settings as the API.
5. Create a frontend static site from `frontend/`: install with `npm ci`, build with `npm run
   build`, and publish `dist/`. Set `VITE_API_URL` to the public API origin at build time. Configure
   SPA fallback routing to `index.html`.
6. Update the API's `CORS_ORIGINS` with the final frontend origin. Provision the first organizer
   through a secured backend shell using `python -m app.cli.create_organizer`.
7. Verify `/health` and `/ready`, then use the public site to register a user, browse an event,
   hold seats, confirm with a retry, cancel, and confirm availability is restored.

Do not put `DATABASE_URL` or `JWT_SECRET` in frontend settings. Public deployment remains a manual
step because it requires the owner's hosting accounts and authorization to publish this code.

## Environment variables

`DATABASE_URL`, `JWT_SECRET`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `HOLD_TTL_SECONDS`
(default 120), `MAX_HOLD_TTL_SECONDS` (default 3600), `MAX_HOLD_QUANTITY`, `EXPIRATION_BATCH_SIZE`, `EXPIRATION_POLL_SECONDS`,
`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `AUTH_LOGIN_RATE_LIMIT`, `AUTH_REGISTER_RATE_LIMIT`,
`ENVIRONMENT`, `LOG_LEVEL`, and `CORS_ORIGINS`.

## Migrations

Alembic (`backend/alembic.ini`, `backend/migrations/`). Run `alembic upgrade head` on deploy.

## CI

`.github/workflows/ci.yml`: backend (Python 3.12 + Postgres 18 service: install, migrate, test)
and frontend (Node 24: install, strict typecheck/build, unit tests).
