"""Health and readiness endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health", summary="Health check")
async def health() -> dict[str, str]:
    """Liveness probe — is the service running?"""
    return {"status": "healthy", "timestamp": datetime.now(UTC).isoformat()}


@router.get("/ready", summary="Readiness check")
async def ready() -> dict[str, str]:
    """
    Readiness probe — is the service ready to accept traffic?

    In production, this would check database connectivity, cache availability,
    and downstream service health.
    """
    # TODO: Add actual readiness checks (DB, Redis, etc.)
    return {"status": "ready", "timestamp": datetime.now(UTC).isoformat()}
