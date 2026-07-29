"""
Authentication middleware — validates JWT tokens and extracts user context.

Supports two modes:
- Development: accepts any request, injects default user context
- Production: validates JWT signature, expiry, and claims via python-jose

Token claims expected:
- sub: user identifier (e.g., "user:john.doe")
- team: team the user belongs to
- roles: list of roles (e.g., ["developer", "admin"])
- exp: expiry timestamp
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from jose import JWTError, jwt
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from core.config import get_settings

# Paths that don't require authentication
PUBLIC_PATHS = {
    "/",
    "/health",
    "/ready",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/api/v1/auth/token",
}


class AuthMiddleware(BaseHTTPMiddleware):
    """
    JWT authentication middleware.

    Extracts and validates the Bearer token from the Authorization header.
    In development mode (APP_ENV=development), auth is optional with default user.
    In production, a valid JWT is required for all non-public endpoints.
    """

    def __init__(self, app, dev_mode: bool = True):
        super().__init__(app)
        self.dev_mode = dev_mode
        settings = get_settings()
        self.secret_key = settings.jwt_secret_key
        self.algorithm = settings.jwt_algorithm

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip auth for public paths
        if request.url.path in PUBLIC_PATHS:
            return await call_next(request)

        # Skip auth for health/ready endpoints with any prefix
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

        if not token:
            return JSONResponse(
                status_code=401,
                content={"error": "unauthorized", "message": "Empty token"},
            )

        # Validate JWT
        claims = self._validate_token(token)
        if claims is None:
            return JSONResponse(
                status_code=401,
                content={"error": "unauthorized", "message": "Invalid or expired token"},
            )

        # Store user context from validated claims
        request.state.user = claims.get("sub", "unknown")
        request.state.team = claims.get("team", "unknown")
        request.state.roles = claims.get("roles", ["user"])

        return await call_next(request)

    def _validate_token(self, token: str) -> dict | None:
        """
        Validate a JWT token and return its claims.

        Returns None if the token is invalid or expired.
        """
        try:
            claims = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm],
                options={"verify_exp": True},
            )
            return claims
        except JWTError:
            return None


# --- Token generation utility (for CLI and testing) ---


def create_access_token(
    user: str,
    team: str,
    roles: list[str] | None = None,
    expires_minutes: int | None = None,
) -> str:
    """
    Create a signed JWT access token.

    Used by the CLI for authentication and by tests.
    """
    from datetime import timedelta

    settings = get_settings()
    expire_mins = expires_minutes or settings.jwt_access_token_expire_minutes

    now = datetime.now(UTC)
    expire = now + timedelta(minutes=expire_mins)

    claims = {
        "sub": user,
        "team": team,
        "roles": roles or ["user"],
        "iat": now,
        "exp": expire,
    }

    return jwt.encode(claims, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
