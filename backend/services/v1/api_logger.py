# /app/backend/services/v1/api_logger.py
# FastAPI middleware that logs every /v1/ API call for analytics and debugging.
#
# Logs: method, path, status code, latency, API key ID, IP address.
# Written to the api_call_logs table for usage dashboards and rate limit analysis.

import time
import logging
from datetime import datetime, timezone

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from sqlalchemy import Column, String, Integer, DateTime

from database import Base, AsyncSessionLocal
from models import generate_uuid

logger = logging.getLogger("strapq.v1.api_logger")


class APICallLog(Base):
    """Log of every /v1/ API request for analytics and usage tracking."""
    __tablename__ = "api_call_logs"

    id          = Column(String(36), primary_key=True, default=generate_uuid)
    api_key_id  = Column(String(36), nullable=True, index=True)
    method      = Column(String(10), nullable=False)
    path        = Column(String(200), nullable=False)
    status_code = Column(Integer, nullable=False)
    latency_ms  = Column(Integer, nullable=True)
    ip_address  = Column(String(45), nullable=True)
    created_at  = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


class V1APILoggerMiddleware(BaseHTTPMiddleware):
    """
    Middleware that logs all /v1/ API calls.

    Only triggers for paths starting with /v1/ to avoid
    logging internal/frontend API calls.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        # Only log v1 API calls
        if not request.url.path.startswith("/v1/"):
            return await call_next(request)

        start_time = time.monotonic()
        response = await call_next(request)
        latency_ms = int((time.monotonic() - start_time) * 1000)

        # Extract API key ID from request state (set by auth dependency)
        api_key_id = None
        if hasattr(request.state, "api_key_id"):
            api_key_id = request.state.api_key_id

        # Get client IP
        ip = request.client.host if request.client else None

        # Log asynchronously — don't block the response
        try:
            async with AsyncSessionLocal() as db:
                log = APICallLog(
                    api_key_id=api_key_id,
                    method=request.method,
                    path=request.url.path[:200],
                    status_code=response.status_code,
                    latency_ms=latency_ms,
                    ip_address=ip,
                )
                db.add(log)
                await db.commit()
        except Exception as exc:
            # Non-critical — don't fail the request
            logger.debug(f"Failed to log API call: {exc}")

        return response
