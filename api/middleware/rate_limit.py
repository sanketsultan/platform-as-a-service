"""
Rate limiting middleware.

Simple in-memory rate limiter for local development.
In production, this would use Redis for distributed rate limiting.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

# Default: 100 requests per minute per client
DEFAULT_RATE_LIMIT = 100
DEFAULT_WINDOW_SECONDS = 60


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Token bucket rate limiter.

    Limits requests per client IP (or per authenticated user in production).
    Returns 429 Too Many Requests when the limit is exceeded.
    """

    def __init__(
        self,
        app,
        requests_per_minute: int = DEFAULT_RATE_LIMIT,
    ):
        super().__init__(app)
        self.max_requests = requests_per_minute
        self.window_seconds = DEFAULT_WINDOW_SECONDS
        # In-memory store: {client_key: [(timestamp, ...)]}
        self._requests: dict[str, list[float]] = defaultdict(list)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip rate limiting for health checks
        if request.url.path in ("/health", "/ready"):
            return await call_next(request)

        client_key = self._get_client_key(request)
        now = time.time()

        # Clean old entries outside the window
        self._requests[client_key] = [ts for ts in self._requests[client_key] if now - ts < self.window_seconds]

        # Check if over limit
        if len(self._requests[client_key]) >= self.max_requests:
            retry_after = int(self.window_seconds - (now - self._requests[client_key][0]))
            return JSONResponse(
                status_code=429,
                content={
                    "error": "rate_limit_exceeded",
                    "message": f"Rate limit of {self.max_requests} requests per minute exceeded",
                    "retry_after_seconds": max(retry_after, 1),
                },
                headers={"Retry-After": str(max(retry_after, 1))},
            )

        # Record this request
        self._requests[client_key].append(now)

        # Add rate limit headers to response
        response = await call_next(request)
        remaining = self.max_requests - len(self._requests[client_key])
        response.headers["X-RateLimit-Limit"] = str(self.max_requests)
        response.headers["X-RateLimit-Remaining"] = str(max(remaining, 0))
        response.headers["X-RateLimit-Reset"] = str(int(now + self.window_seconds))

        return response

    def _get_client_key(self, request: Request) -> str:
        """Get a unique key for the client. Uses IP for now, user ID in production."""
        # Prefer authenticated user if available
        if hasattr(request.state, "user"):
            return f"user:{request.state.user}"
        # Fall back to IP
        client_ip = request.client.host if request.client else "unknown"
        return f"ip:{client_ip}"
