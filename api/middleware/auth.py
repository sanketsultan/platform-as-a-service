"""
Authentication middleware — validates JWT tokens and extracts user context.

In production, this would validate against an OIDC provider.
For local development, it accepts a simple Bearer token or skips auth.
"""

from __future__ import annotations

from collections.abc import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

# Paths that don't require authentication
PUBLIC_PATHS = {
    "/",
    "/health",
    "/ready",
    "/docs",
    "/openapi.json",
    "/redoc",
}


class AuthMiddleware(BaseHTTPMiddleware):
    """
    JWT authentication middleware.

    Extracts and validates the Bearer token from the Authorization header.
    In development mode (APP_ENV=development), auth is optional.
    """

    def __init__(self, app, dev_mode: bool = True):
        super().__init__(app)
        self.dev_mode = dev_mode

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip auth for public paths
        if request.url.path in PUBLIC_PATHS:
            return await call_next(request)

        # Skip auth for health/ready endpoints with prefix
        if request.url.path.endswith(("/health", "/ready")):
            return await call_next(request)

        # Extract token
        auth_header = request.headers.get("Authorization", "")

        if not auth_header and self.dev_mode:
            # Dev mode: allow unauthenticated requests with a default user
            request.state.user = "dev-user"
            request.state.team = "dev-team"
            request.state.roles = ["admin"]
            return await call_next(request)

        if not auth_header.startswith("Bearer "):
            return JSONResponse(
                status_code=401,
                content={
                    "error": "unauthorized",
                    "message": "Missing or invalid Authorization header. Expected: Bearer <token>",
                },
            )

        token = auth_header.removeprefix("Bearer ").strip()

        # In production: validate JWT signature, expiry, claims
        # For now: accept any non-empty token and extract basic info
        if not token:
            return JSONResponse(
                status_code=401,
                content={"error": "unauthorized", "message": "Empty token"},
            )

        # Store user context from token (simplified for Phase 1)
        request.state.user = self._extract_user(token)
        request.state.team = self._extract_team(token)
        request.state.roles = self._extract_roles(token)

        return await call_next(request)

    def _extract_user(self, token: str) -> str:
        """Extract user identifier from token. Simplified for Phase 1."""
        # In production: decode JWT and extract sub claim
        return "authenticated-user"

    def _extract_team(self, token: str) -> str:
        """Extract team from token claims."""
        return "default-team"

    def _extract_roles(self, token: str) -> list[str]:
        """Extract roles from token claims."""
        return ["user"]
