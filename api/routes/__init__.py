"""API route definitions."""

from api.routes.health import router as health_router
from api.routes.resources import router as resources_router

__all__ = ["health_router", "resources_router"]
