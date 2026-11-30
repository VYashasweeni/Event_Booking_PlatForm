"""PostgreSQL-backed per-client limits for public authentication endpoints."""

import hashlib
import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.db.session import async_session_maker

logger = logging.getLogger(__name__)


class AuthRateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        limits = {
            ("POST", "/api/auth/login"): settings.AUTH_LOGIN_RATE_LIMIT,
            ("POST", "/api/auth/register"): settings.AUTH_REGISTER_RATE_LIMIT,
        }
        limit = limits.get((request.method, request.url.path))
        if limit is None:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        raw_key = f"{request.method}:{request.url.path}:{client_ip}"
        bucket_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        try:
            async with async_session_maker() as session:
                async with session.begin():
                    count = await session.scalar(
                        text("""
                            INSERT INTO rate_limit_buckets
                                (bucket_key, window_start, request_count)
                            VALUES (
                                :bucket_key,
                                date_trunc('minute', clock_timestamp()),
                                1
                            )
                            ON CONFLICT (bucket_key, window_start)
                            DO UPDATE SET request_count = rate_limit_buckets.request_count + 1
                            RETURNING request_count
                        """),
                        {"bucket_key": bucket_key},
                    )
                    await session.execute(text("""
                        DELETE FROM rate_limit_buckets
                        WHERE window_start < clock_timestamp() - interval '1 day'
                    """))
        except Exception:
            logger.exception("Authentication rate limit check failed")
            return JSONResponse(
                status_code=503,
                content={"detail": {"code": "AUTH_RATE_LIMIT_UNAVAILABLE", "message": "Authentication is temporarily unavailable."}},
            )

        if count is not None and count > limit:
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": "60"},
                content={"detail": {"code": "RATE_LIMITED", "message": "Too many authentication requests."}},
            )
        return await call_next(request)
