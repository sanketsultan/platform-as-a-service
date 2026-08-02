"""
Operations base — interface for automated operational tasks.

Each operation:
- Runs on a schedule (cron-like) or on-demand
- Scans resources and produces findings/actions
- Is idempotent (safe to run multiple times)
- Emits structured results for audit and alerting
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from core.models.base import Resource


class OperationSeverity(StrEnum):
    """Severity of an operation finding."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class OperationAction(StrEnum):
    """Action taken or recommended by an operation."""

    ALERT = "alert"  # Notify team, no auto-action
    REMEDIATE = "remediate"  # Auto-fix applied
    DECOMMISSION = "decommission"  # Resource should be destroyed
    RECOMMEND = "recommend"  # Suggestion, no action taken
    SKIP = "skip"  # Resource doesn't need attention


@dataclass
class OperationFinding:
    """A single finding from an operation scan."""

    resource_id: str
    resource_kind: str
    team: str
    finding: str
    severity: OperationSeverity
    action: OperationAction
    details: dict[str, Any] = field(default_factory=dict)
    remediation: str | None = None
    auto_remediated: bool = False


@dataclass
class OperationResult:
    """Result of running an operation across all resources."""

    operation_name: str
    success: bool
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    resources_scanned: int = 0
    findings: list[OperationFinding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def critical_findings(self) -> list[OperationFinding]:
        return [f for f in self.findings if f.severity == OperationSeverity.CRITICAL]

    @property
    def actionable_findings(self) -> list[OperationFinding]:
        return [f for f in self.findings if f.action != OperationAction.SKIP]

    def to_dict(self) -> dict[str, Any]:
        return {
            "operation": self.operation_name,
            "success": self.success,
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "resources_scanned": self.resources_scanned,
            "findings_count": len(self.findings),
            "critical_count": len(self.critical_findings),
            "actionable_count": len(self.actionable_findings),
            "errors": self.errors,
        }


class OperationSchedule(StrEnum):
    """How often an operation should run."""

    EVERY_5_MINUTES = "*/5 * * * *"
    EVERY_HOUR = "0 * * * *"
    EVERY_6_HOURS = "0 */6 * * *"
    DAILY = "0 2 * * *"  # 2 AM UTC
    WEEKLY = "0 2 * * 0"  # Sunday 2 AM UTC


class Operation(ABC):
    """Abstract base for an automated operation."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Operation name (used for logging and API)."""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable description."""
        ...

    @property
    @abstractmethod
    def schedule(self) -> OperationSchedule:
        """How often this operation should run."""
        ...

    @abstractmethod
    async def run(self, resources: list[Resource]) -> OperationResult:
        """
        Run the operation against a list of resources.

        Should scan each resource and produce findings.
        """
        ...


class OperationsRunner:
    """
    Registry and executor for all operations.

    In production, operations would be triggered by a scheduler (Celery Beat,
    Kubernetes CronJob, etc.). This runner allows on-demand execution and
    provides a unified interface for the API.
    """

    def __init__(self) -> None:
        self._operations: dict[str, Operation] = {}

    def register(self, operation: Operation) -> None:
        """Register an operation."""
        self._operations[operation.name] = operation

    def list_operations(self) -> list[dict[str, str]]:
        """List all registered operations with their schedules."""
        return [
            {
                "name": op.name,
                "description": op.description,
                "schedule": op.schedule,
            }
            for op in self._operations.values()
        ]

    async def run_operation(self, name: str, resources: list[Resource]) -> OperationResult:
        """Run a specific operation by name."""
        operation = self._operations.get(name)
        if not operation:
            return OperationResult(
                operation_name=name,
                success=False,
                errors=[f"Operation '{name}' not found"],
            )

        result = await operation.run(resources)
        result.completed_at = datetime.now(UTC)
        return result

    async def run_all(self, resources: list[Resource]) -> list[OperationResult]:
        """Run all registered operations."""
        results = []
        for operation in self._operations.values():
            result = await operation.run(resources)
            result.completed_at = datetime.now(UTC)
            results.append(result)
        return results
