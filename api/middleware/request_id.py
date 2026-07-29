"""Request ID middleware — attaches a unique ID to every request for tracing."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Attaches a unique request ID to every request.

    If the client sends an X-Request-ID header, it's used as-is.
    Otherwise, a new UUID is generated.

    The request ID is:
    - Stored in request.state for downstream use
    - Added to the response as X-Request-ID header
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request.state.request_id = request_id

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
