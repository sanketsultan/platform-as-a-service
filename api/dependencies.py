"""
FastAPI dependencies for authentication and authorization.

Provides reusable dependency functions that extract user context
from the request and enforce permissions.
"""

from __future__ import annotations

from fastapi import HTTPException, Request

from core.rbac import AuthorizationError, Permission, UserContext, authorize


def get_current_user(request: Request) -> UserContext:
    """
    Extract the authenticated user context from the request.

    This is populated by the AuthMiddleware.
    """
    user = getattr(request.state, "user", None)
    team = getattr(request.state, "team", None)
    roles = getattr(request.state, "roles", ["user"])

    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    return UserContext(user=user, team=team or "unknown", roles=roles)


def require_permission(permission: Permission, resource_team: str | None = None):
    """
    Factory for permission-checking dependencies.

    Usage in routes:
        @router.post("/approve")
        async def approve(user: UserContext = Depends(require_admin)):
            ...
    """

    def checker(request: Request) -> UserContext:
        user_ctx = get_current_user(request)
        try:
            authorize(user_ctx, permission, resource_team)
        except AuthorizationError as e:
            raise HTTPException(status_code=403, detail=str(e)) from e
        return user_ctx

    return checker


def require_admin(request: Request) -> UserContext:
    """Require admin or platform-admin role."""
    user_ctx = get_current_user(request)
    if not user_ctx.is_admin:
        raise HTTPException(
            status_code=403,
            detail=f"Admin access required. Your role: '{user_ctx.highest_role}'",
        )
    return user_ctx


def require_platform_admin(request: Request) -> UserContext:
    """Require platform-admin role."""
    user_ctx = get_current_user(request)
    if not user_ctx.is_platform_admin:
        raise HTTPException(
            status_code=403,
            detail=f"Platform admin access required. Your role: '{user_ctx.highest_role}'",
        )
    return user_ctx
