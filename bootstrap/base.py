"""
Bootstrap layer base — interface and orchestration for post-provision setup.

After infrastructure is provisioned (e.g., EKS cluster exists), the bootstrap
layer configures it for production use:
- RBAC (team access, namespace creation)
- Observability (monitoring agents, dashboards, log shipping)
- Network policies (zero-trust, deny-all default)
- Security agents (Falco, vulnerability scanning)
- Cost controls (budget alerts, idle detection)
- GitOps (ArgoCD/Flux bootstrap)

Each bootstrap step is:
- Idempotent (safe to re-run)
- Independent (can fail without blocking others, unless critical)
- Auditable (emits structured results)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import structlog

from core.models.base import Resource
from provisioners.base import ProvisionResult

logger = structlog.get_logger(__name__)


@dataclass
class BootstrapStepResult:
    """Result of a single bootstrap step."""

    step_name: str
    success: bool
    critical: bool = False  # If True, failure blocks the resource from becoming READY
    message: str = ""
    error: str | None = None
    outputs: dict[str, Any] = field(default_factory=dict)
    duration_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step_name,
            "success": self.success,
            "critical": self.critical,
            "message": self.message,
            "error": self.error,
            "outputs": self.outputs,
        }


class BootstrapStep(ABC):
    """Abstract base for a single bootstrap step."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable name of this step."""
        ...

    @property
    def critical(self) -> bool:
        """If True, failure of this step prevents the resource from becoming READY."""
        return False

    @abstractmethod
    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """Execute this bootstrap step."""
        ...


class ResourceBootstrapper:
    """
    Orchestrates all bootstrap steps for a resource after provisioning.

    Steps are executed in order. Non-critical failures are logged but
    don't prevent the resource from reaching READY state.
    """

    def __init__(self, steps: list[BootstrapStep] | None = None):
        self._steps = steps or []

    def add_step(self, step: BootstrapStep) -> None:
        """Add a bootstrap step."""
        self._steps.append(step)

    async def bootstrap(self, resource: Resource, provision_result: ProvisionResult) -> list[dict[str, Any]]:
        """
        Run all bootstrap steps in order.

        Returns a list of step results (as dicts for the orchestrator).
        """
        results: list[dict[str, Any]] = []
        outputs = provision_result.outputs

        for step in self._steps:
            log = logger.bind(step=step.name, resource_id=resource.id)
            log.info("bootstrap.step_started")

            try:
                result = await step.execute(resource, outputs)
                results.append(result.to_dict())

                if result.success:
                    log.info("bootstrap.step_completed", message=result.message)
                else:
                    log.warning(
                        "bootstrap.step_failed",
                        error=result.error,
                        critical=result.critical,
                    )
            except Exception as e:
                log.error("bootstrap.step_exception", error=str(e))
                results.append(
                    BootstrapStepResult(
                        step_name=step.name,
                        success=False,
                        critical=step.critical,
                        error=str(e),
                    ).to_dict()
                )

        return results
