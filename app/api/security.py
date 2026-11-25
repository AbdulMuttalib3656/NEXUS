"""Request guard for the REST API.

Write requests (POST/PUT/PATCH/DELETE) must send the configured key in the
``X-API-Key`` header. They are also rate limited per client IP so a single
caller can't flood the system with missions. Reads stay open so the dashboard
can show status without a key.
"""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config.settings import get_settings

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class ApiGuardMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_writes_per_minute: int = 30) -> None:
        super().__init__(app)
        self.max_writes = max_writes_per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _rate_limited(self, client: str) -> bool:
        now = time.monotonic()
        hits = self._hits[client]
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= self.max_writes:
            return True
        hits.append(now)
        return False

    async def dispatch(self, request: Request, call_next):
        if request.method in WRITE_METHODS and request.url.path.startswith("/api/"):
            expected = get_settings().nexus_api_key.get_secret_value()
            given = request.headers.get("x-api-key", "")
            if not hmac.compare_digest(given.encode(), expected.encode()):
                return JSONResponse({"detail": "Missing or invalid API key"}, status_code=401)

            client = request.client.host if request.client else "unknown"
            if self._rate_limited(client):
                return JSONResponse(
                    {"detail": "Too many requests, slow down"},
                    status_code=429,
                    headers={"Retry-After": "60"},
                )
        return await call_next(request)
