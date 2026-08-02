"""
Operations API routes.

Provides endpoints to view and trigger automated operations:
- List registered operations
- Trigger an operation on-demand
- View operation results
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from api.routes.resources import _resources
from operations import create_default_runner

router = APIRouter(prefix="/api/v1/operations", tags=["operations"])


@router.get(
    "",
    summary="List operations",
    description="List all registered automated operations and their schedules.",
)
async def list_operations() -> list[dict[str, str]]:
    """List all available operations."""
    runner = create_default_runner()
    return runner.list_operations()


@router.post(
    "/{operation_name}/run",
    summary="Run an operation",
    description="Trigger an operation on-demand. Scans all active resources.",
)
async def run_operation(operation_name: str) -> dict[str, Any]:
    """Run a specific operation against all resources."""
    runner = create_default_runner()
    resources = list(_resources.values())

    result = await runner.run_operation(operation_name, resources)

    if not result.success and result.errors and f"Operation '{operation_name}' not found" in result.errors:
        raise HTTPException(status_code=404, detail=f"Operation '{operation_name}' not found")

    return result.to_dict()


@router.post(
    "/run-all",
    summary="Run all operations",
    description="Trigger all registered operations. Returns combined results.",
)
async def run_all_operations() -> dict[str, Any]:
    """Run all operations against all resources."""
    runner = create_default_runner()
    resources = list(_resources.values())

    results = await runner.run_all(resources)

    return {
        "operations_run": len(results),
        "results": [r.to_dict() for r in results],
        "total_findings": sum(len(r.findings) for r in results),
        "critical_findings": sum(len(r.critical_findings) for r in results),
    }
