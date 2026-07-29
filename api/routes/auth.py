"""
Authentication routes — token issuance for the CLI and service accounts.

In production, this would validate against an OIDC provider (Okta, AWS SSO, etc.).
For local development, it issues tokens with any team/user combination.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from api.middleware.auth import create_access_token

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class TokenRequest(BaseModel):
    """Request body for token generation."""

    user: str = Field(description="User identifier (e.g., 'john.doe')")
    team: str = Field(description="Team the user belongs to")
    roles: list[str] = Field(default=["user"], description="Roles: user, admin, platform-admin")


class TokenResponse(BaseModel):
    """Response with a signed JWT."""

    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int = 30
    user: str
    team: str
    roles: list[str]


@router.post(
    "/token",
    response_model=TokenResponse,
    summary="Get access token",
    description="Issue a JWT access token for API authentication. "
    "In production, this would require OIDC/SSO validation.",
)
async def get_token(body: TokenRequest) -> TokenResponse:
    """Issue a JWT token for the given user/team."""
    token = create_access_token(
        user=body.user,
        team=body.team,
        roles=body.roles,
    )

    return TokenResponse(
        access_token=token,
        user=body.user,
        team=body.team,
        roles=body.roles,
    )
