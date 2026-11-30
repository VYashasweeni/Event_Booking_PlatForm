from fastapi import FastAPI, Request, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from asyncpg.exceptions import UniqueViolationError

from app.core.config import settings
from app.api import auth, events, holds, bookings, me, health
from app.middleware.rate_limit import AuthRateLimitMiddleware
import app.models.rate_limit  # noqa: F401 - register middleware table metadata
from app.core.logging import configure_logging
from app.db.session import engine


configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(title="SeatFlow", version="0.1.0", lifespan=lifespan)
app.add_middleware(AuthRateLimitMiddleware)

cors_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials="*" not in cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict):
        detail = exc.detail
    else:
        code = {
            401: "INVALID_CREDENTIALS",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "INVALID_STATE_TRANSITION",
        }.get(exc.status_code, "REQUEST_FAILED")
        detail = {"code": code, "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content={"detail": detail})


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": {"code": "INVALID_REQUEST", "message": "The request is invalid."}},
    )


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    # Map unique constraint violations (e.g. idempotency key conflict) to 409
    if isinstance(getattr(exc, "orig", None), UniqueViolationError):
        return JSONResponse(
            status_code=409,
            content={"detail": {"code": "CONFLICT", "message": "The request conflicts with existing data."}},
        )
    return JSONResponse(
        status_code=400,
        content={"detail": {"code": "INVALID_REQUEST", "message": "The request violates a data constraint."}},
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_error_handler(request: Request, exc: SQLAlchemyError):
    return JSONResponse(
        status_code=500,
        content={"detail": {"code": "INTERNAL_ERROR", "message": "The request could not be completed."}},
    )


# Routers
app.include_router(auth.router, prefix="/api")
app.include_router(events.router, prefix="/api")
app.include_router(holds.router, prefix="/api")
app.include_router(holds.cancel_router, prefix="/api")
app.include_router(bookings.router, prefix="/api")
app.include_router(bookings.booking_router, prefix="/api")
app.include_router(me.router, prefix="/api")
app.include_router(health.router, prefix="")
