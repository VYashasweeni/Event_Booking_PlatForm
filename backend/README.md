# SeatFlow Backend

FastAPI + SQLAlchemy 2.0 async + asyncpg + Alembic.

## Local dev

```
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

The dev PostgreSQL cluster runs on port 5433 (user `seatflow`, database `seatflow`).
Copy `.env.example` to `.env` and adjust `DATABASE_URL` if needed.

```
alembic upgrade head
uvicorn app.main:app --reload --port 8000
python -m app.workers.expiration_worker   # separate process
```

## Tests

```
pytest
```
