"""
Operations API routes — protected by role.

- List operations: admin+
- Run operations: platform-admin only
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import require_admin, require_platform_admin
from api.routes.resources import _resources
from core.rbac import UserContext
from operations import create_default_runner

router = APIRouter(prefix="/api/v1/operations", tags=["operations"])


@router.get(
    "",
    summary="List operations (admin+)",
    description="List all registered automated operations and their schedules.",
)
async def list_operations(user_ctx: UserContext = Depends(require_admin)) -> list[dict[str, str]]:
    """List all available operations — admin and above."""
    runner = create_default_runner()
    return runner.list_operations()


@router.post(
    "/{operation_name}/run",
    summary="Run an operation (platform-admin only)",
    description="Trigger an operation on-demand. Scans all active resources.",
)
async def run_operation(
    operation_name: str,
    user_ctx: UserContext = Depends(require_platform_admin),
) -> dict[str, Any]:
    """Run a specific operation — platform-admin only."""
    runner = create_default_runner()
    resources = list(_resources.values())

    result = await runner.run_operation(operation_name, resources)

    if not result.success and result.errors and f"Operation '{operation_name}' not found" in result.errors:
        raise HTTPException(status_code=404, detail=f"Operation '{operation_name}' not found")

    return result.to_dict()


@router.post(
    "/run-all",
    summary="Run all operations (platform-admin only)",
    description="Trigger all registered operations. Returns combined results.",
)
async def run_all_operations(user_ctx: UserContext = Depends(require_platform_admin)) -> dict[str, Any]:
    """Run all operations — platform-admin only."""
    runner = create_default_runner()
    resources = list(_resources.values())

    results = await runner.run_all(resources)

    return {
        "operations_run": len(results),
        "results": [r.to_dict() for r in results],
        "total_findings": sum(len(r.findings) for r in results),
        "critical_findings": sum(len(r.critical_findings) for r in results),
    }
