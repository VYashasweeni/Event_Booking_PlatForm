# SeatFlow Deployment

## Supabase database

The backend uses Supabase as managed PostgreSQL through SQLAlchemy and `asyncpg`. It does not use
the Supabase JavaScript server package: database transactions, row locks, and the existing FastAPI
authentication flow run in Python. Use the Supabase project's direct connection values:

```text
postgresql+asyncpg://postgres:<URL-ENCODED-DATABASE-PASSWORD>@db.htiqmwelaxtagjowblvn.supabase.co:5432/postgres?ssl=require
```

Set `DATABASE_URL` only in backend and worker environments. Run `alembic upgrade head` as the
backend release/pre-deploy command. Keep `TEST_DATABASE_URL` on a separate test project because the
test fixture drops and recreates tables.

The browser should never receive the database password, Supabase secret key, or `DATABASE_URL`.
The supplied publishable key and project URL are not needed by this backend's existing login flow.

## Services

- Deploy `backend/Dockerfile` as the FastAPI service, with `DATABASE_URL`, a unique `JWT_SECRET` of
  at least 32 characters, `ENVIRONMENT=production`, `LOG_LEVEL=info`, and exact `CORS_ORIGINS`.
- Deploy a worker from the same image with command `python -m app.workers.expiration_worker` and
  the same `DATABASE_URL`.
- Deploy `frontend/` as a static site and set `VITE_API_URL` to the API origin at build time.
- Or use `docker compose up --build`; Compose runs migrations and the application services but does
  not start a local database server.

Provision the first organizer with `python -m app.cli.create_organizer` from a secured backend
shell. Verify `/health` and `/ready`, then exercise event browsing, holds, booking confirmation,
and cancellation after deployment.
