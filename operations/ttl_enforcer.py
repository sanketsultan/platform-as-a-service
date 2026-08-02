"""
TTL Enforcer — auto-decommissions expired non-production resources.

Ensures non-production resources don't live forever:
- Warns teams 24h before expiry
- Auto-decommissions on TTL expiry
- Supports TTL extension requests
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from core.models.base import Environment, Resource, ResourceStatus
from operations.base import (
    Operation,
    OperationAction,
    OperationFinding,
    OperationResult,
    OperationSchedule,
    OperationSeverity,
)

# Default TTL for resources without explicit TTL
DEFAULT_TTL_HOURS = 72

# Warning threshold — alert this many hours before expiry
WARNING_HOURS_BEFORE = 24


class TTLEnforcer(Operation):
    """
    Enforces time-to-live policies on non-production resources.

    Runs every hour. Actions:
    - Resources expiring within 24h → warning alert to team
    - Resources past TTL → auto-decommission
    - Production resources → skip (no TTL)
    """

    @property
    def name(self) -> str:
        return "ttl_enforcer"

    @property
    def description(self) -> str:
        return "Auto-decommissions expired non-production resources"

    @property
    def schedule(self) -> OperationSchedule:
        return OperationSchedule.EVERY_HOUR

    async def run(self, resources: list[Resource]) -> OperationResult:
        """Check all non-production resources for TTL expiry."""
        findings: list[OperationFinding] = []
        scanned = 0
        now = datetime.now(UTC)

        for resource in resources:
            # Skip production (no TTL) and already-terminal resources
            if resource.environment == Environment.PRODUCTION:
                continue
            if resource.status in (ResourceStatus.DELETED, ResourceStatus.DECOMMISSIONING):
                continue

            scanned += 1

            # Determine TTL
            ttl_hours = resource.metadata.ttl_hours or DEFAULT_TTL_HOURS
            expiry_time = resource.created_at + timedelta(hours=ttl_hours)
            hours_remaining = (expiry_time - now).total_seconds() / 3600

            if hours_remaining <= 0:
                # EXPIRED — decommission
                findings.append(
                    OperationFinding(
                        resource_id=resource.id,
                        resource_kind=resource.kind,
                        team=resource.team,
                        finding=f"Resource TTL expired ({ttl_hours}h). Created {resource.created_at.isoformat()}",
                        severity=OperationSeverity.MEDIUM,
                        action=OperationAction.DECOMMISSION,
                        details={
                            "ttl_hours": ttl_hours,
                            "expired_at": expiry_time.isoformat(),
                            "hours_overdue": abs(hours_remaining),
                        },
                        remediation="Resource will be auto-decommissioned. Extend TTL if still needed.",
                    )
                )
            elif hours_remaining <= WARNING_HOURS_BEFORE:
                # EXPIRING SOON — warn
                findings.append(
                    OperationFinding(
                        resource_id=resource.id,
                        resource_kind=resource.kind,
                        team=resource.team,
                        finding=f"Resource expires in {hours_remaining:.1f}h (TTL: {ttl_hours}h)",
                        severity=OperationSeverity.LOW,
                        action=OperationAction.ALERT,
                        details={
                            "ttl_hours": ttl_hours,
                            "expires_at": expiry_time.isoformat(),
                            "hours_remaining": round(hours_remaining, 1),
                        },
                        remediation="Extend TTL via API or let resource auto-decommission.",
                    )
                )

        expired_count = len([f for f in findings if f.action == OperationAction.DECOMMISSION])
        warning_count = len([f for f in findings if f.action == OperationAction.ALERT])

        return OperationResult(
            operation_name=self.name,
            success=True,
            resources_scanned=scanned,
            findings=findings,
            metadata={
                "expired": expired_count,
                "expiring_soon": warning_count,
                "healthy": scanned - expired_count - warning_count,
            },
        )
