"""
FastAPI application factory.

Creates and configures the Platform-as-a-Service API application.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.middleware.auth import AuthMiddleware
from api.middleware.rate_limit import RateLimitMiddleware
from api.middleware.request_id import RequestIDMiddleware
from api.routes.auth import router as auth_router
from api.routes.health import router as health_router
from api.routes.operations import router as operations_router
from api.routes.resources import router as resources_router


def create_app(dev_mode: bool = True) -> FastAPI:
    """
    Create and configure the FastAPI application.

    Args:
        dev_mode: If True, relaxes auth requirements for local development.
    """
    app = FastAPI(
        title="Platform as a Service",
        description=(
            "Internal self-service platform for provisioning "
            "Well-Architected infrastructure. Every resource is compliant "
            "with the six AWS Well-Architected pillars by default."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # --- Middleware (order matters: outermost first) ---

    # CORS — allow all origins in dev, restrict in production
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if dev_mode else ["https://platform.internal"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Request ID — must be early so all downstream middleware/routes have it
    app.add_middleware(RequestIDMiddleware)

    # Rate limiting
    app.add_middleware(RateLimitMiddleware, requests_per_minute=100)

    # Authentication
    app.add_middleware(AuthMiddleware, dev_mode=dev_mode)

    # --- Routes ---
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(resources_router)
    app.include_router(operations_router)

    return app


# Default application instance
app = create_app(dev_mode=True)
