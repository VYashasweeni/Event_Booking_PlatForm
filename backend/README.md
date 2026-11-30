# SeatFlow Backend

FastAPI + SQLAlchemy async + asyncpg + Alembic, backed by Supabase's managed PostgreSQL database.

This folder is the Python backend and has no `package.json`; do not run `npm install` here. Install
its dependencies with `pip`. The `@supabase/server` npm package is not used by this FastAPI app.

## Development

1. Copy `.env.example` to `.env` and replace `[YOUR-DATABASE-PASSWORD]` in `DATABASE_URL` with the
   database password from Supabase Database Settings. URL-encode special characters.
2. Install and run the backend:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   python -m pip install -e ".[dev]"
   alembic upgrade head
   uvicorn app.main:app --reload --port 8000
   ```

3. Run `python -m app.workers.expiration_worker` in a second terminal.

The database URL uses the project's direct PostgreSQL endpoint with SSL. Keep it in the backend
environment; never expose it to the frontend.

## Tests

Tests recreate their database schema. Set `TEST_DATABASE_URL` to a separate Supabase project/database
before running `pytest`; never use the production project as the test database.
