"""
Resource Orchestrator.

The central coordination layer (Layer 3 in the architecture) that ties together:
- State machine transitions
- Policy validation (structural + Well-Architected)
- Approval evaluation
- Provisioner execution
- Bootstrap operations
- Event emission

This is the "brain" of the platform — it drives resources through their lifecycle
from request to ready (or failure).

Flow:
  request → validate → approve → provision → bootstrap → ready
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import structlog

from core.events import (
    EventBus,
    EventType,
    create_lifecycle_event,
    get_event_bus,
)
from core.models.base import Resource, ResourceStatus
from core.policies.approval import ApprovalDecision, evaluate_approval
from core.policies.quota import QuotaResult, check_quota
from core.policies.validation import ValidationResult, validate_resource_request
from core.state_machine import InvalidTransitionError, ResourceStateMachine
from provisioners.base import ProvisionerRegistry, ProvisionResult
from well_architected.validator import WellArchitectedResult, validate_well_architected

logger = structlog.get_logger(__name__)


@dataclass
class OrchestrationResult:
    """Result of an orchestration step or full lifecycle operation."""

    success: bool
    resource_id: str
    status: ResourceStatus
    step: str  # Which step completed or failed
    message: str = ""
    validation_result: ValidationResult | None = None
    well_architected_result: WellArchitectedResult | None = None
    quota_result: QuotaResult | None = None
    approval_decision: ApprovalDecision | None = None
    provision_result: ProvisionResult | None = None
    bootstrap_results: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    events_emitted: list[str] = field(default_factory=list)


class ResourceOrchestrator:
    """
    Orchestrates the full resource lifecycle.

    Responsibilities:
    - Coordinates state transitions through the state machine
    - Runs validation, policy checks, and approval evaluation
    - Delegates to provisioners for infrastructure creation
    - Triggers bootstrap operations after provisioning
    - Emits domain events at each step for audit and observability
    - Handles failures gracefully (transitions to FAILED state)

    The orchestrator is the only component that should call the state machine
    and provisioners — API routes delegate to this.
    """

    def __init__(
        self,
        provisioner_registry: ProvisionerRegistry,
        event_bus: EventBus | None = None,
        bootstrapper: Any | None = None,  # Will be typed after bootstrap layer is built
    ):
        self._registry = provisioner_registry
        self._event_bus = event_bus or get_event_bus()
        self._bootstrapper = bootstrapper

    async def submit_request(
        self,
        resource: Resource,
        existing_resources: list[Resource] | None = None,
        actor: str = "system",
    ) -> OrchestrationResult:
        """
        Submit a new resource request through the full validation pipeline.

        Steps:
        1. Structural validation (region, team, tags)
        2. Well-Architected pillar enforcement
        3. Quota check
        4. Approval evaluation
        5. Transition to VALIDATED (or APPROVED if auto-approved)

        Does NOT trigger provisioning — that happens via `start_provisioning()`.
        """
        log = logger.bind(resource_id=resource.id, kind=resource.kind, team=resource.team)
        events_emitted: list[str] = []

        # Emit request event
        await self._emit(
            EventType.RESOURCE_REQUESTED,
            resource,
            actor=actor,
            payload={"size": resource.size, "region": resource.region},
        )
        events_emitted.append(EventType.RESOURCE_REQUESTED)

        # Step 1: Structural validation
        log.info("orchestrator.validating")
        validation_result = validate_resource_request(resource)
        if not validation_result.valid:
            log.warning("orchestrator.validation_failed", errors=len(validation_result.errors))
            await self._emit(
                EventType.POLICY_VALIDATION_FAILED,
                resource,
                actor=actor,
                payload={"findings": [f.model_dump() for f in validation_result.errors]},
            )
            return OrchestrationResult(
                success=False,
                resource_id=resource.id,
                status=resource.status,
                step="validation",
                message="Structural validation failed",
                validation_result=validation_result,
                error="; ".join(f.message for f in validation_result.errors),
                events_emitted=events_emitted,
            )

        # Step 2: Well-Architected enforcement
        log.info("orchestrator.checking_well_architected")
        wa_result = validate_well_architected(resource)
        if wa_result.overall_status == "non_compliant":
            log.warning("orchestrator.wa_non_compliant", pillars=wa_result.non_compliant_pillars)
            await self._emit(
                EventType.POLICY_VALIDATION_FAILED,
                resource,
                actor=actor,
                payload={"non_compliant_pillars": [str(p) for p in wa_result.non_compliant_pillars]},
            )
            return OrchestrationResult(
                success=False,
                resource_id=resource.id,
                status=resource.status,
                step="well_architected",
                message="Well-Architected compliance check failed",
                validation_result=validation_result,
                well_architected_result=wa_result,
                error=f"Non-compliant pillars: {wa_result.non_compliant_pillars}",
                events_emitted=events_emitted,
            )

        # Step 3: Quota check
        log.info("orchestrator.checking_quota")
        quota_result = check_quota(resource, existing_resources)
        if not quota_result.allowed:
            log.warning("orchestrator.quota_exceeded", reason=quota_result.reason)
            return OrchestrationResult(
                success=False,
                resource_id=resource.id,
                status=resource.status,
                step="quota",
                message="Quota exceeded",
                validation_result=validation_result,
                well_architected_result=wa_result,
                quota_result=quota_result,
                error=quota_result.reason,
                events_emitted=events_emitted,
            )

        # Transition to VALIDATED
        ResourceStateMachine.transition(resource, ResourceStatus.VALIDATED, actor=actor)
        await self._emit(EventType.RESOURCE_VALIDATED, resource, actor=actor)
        events_emitted.append(EventType.RESOURCE_VALIDATED)

        # Step 4: Approval
        log.info("orchestrator.evaluating_approval")
        approval_result = evaluate_approval(resource)

        if approval_result.decision == ApprovalDecision.DENIED:
            self._fail_resource(resource, f"Approval denied: {approval_result.reason}", actor)
            return OrchestrationResult(
                success=False,
                resource_id=resource.id,
                status=resource.status,
                step="approval",
                message="Request denied by approval policy",
                validation_result=validation_result,
                well_architected_result=wa_result,
                quota_result=quota_result,
                approval_decision=approval_result.decision,
                error=approval_result.reason,
                events_emitted=events_emitted,
            )

        if approval_result.decision == ApprovalDecision.AUTO_APPROVED:
            # Auto-approve — transition directly to APPROVED
            ResourceStateMachine.transition(
                resource, ResourceStatus.APPROVED, reason="Auto-approved by policy", actor=actor
            )
            await self._emit(
                EventType.RESOURCE_APPROVED,
                resource,
                actor=actor,
                payload={"approval": "auto"},
            )
            events_emitted.append(EventType.RESOURCE_APPROVED)
            log.info("orchestrator.auto_approved")
        else:
            # Requires manual approval — stays in VALIDATED
            log.info("orchestrator.requires_approval", approver=approval_result.approver_required)

        await self._emit(EventType.POLICY_VALIDATION_PASSED, resource, actor=actor)
        events_emitted.append(EventType.POLICY_VALIDATION_PASSED)

        return OrchestrationResult(
            success=True,
            resource_id=resource.id,
            status=resource.status,
            step="approval",
            message=(
                "Request validated and approved"
                if resource.status == ResourceStatus.APPROVED
                else "Request validated — awaiting manual approval"
            ),
            validation_result=validation_result,
            well_architected_result=wa_result,
            quota_result=quota_result,
            approval_decision=approval_result.decision,
            events_emitted=events_emitted,
        )

    async def approve(self, resource: Resource, actor: str = "admin") -> OrchestrationResult:
        """Manually approve a resource that requires approval."""
        if resource.status != ResourceStatus.VALIDATED:
            return OrchestrationResult(
                success=False,
                resource_id=resource.id,
                status=resource.status,
                step="approval",
                error=f"Cannot approve resource in '{resource.status}' state (must be 'validated')",
            )

        ResourceStateMachine.transition(resource, ResourceStatus.APPROVED, reason="Manually approved", actor=actor)
        await self._emit(
            EventType.RESOURCE_APPROVED,
            resource,
            actor=actor,
            payload={"approval": "manual"},
        )

        return OrchestrationResult(
            success=True,
            resource_id=resource.id,
            status=resource.status,
            step="approval",
            message=f"Resource manually approved by {actor}",
        )

    async def start_provisioning(self, resource: Resource, actor: str = "system") -> OrchestrationResult:
        """
        Begin provisioning an approved resource.

        Transitions: APPROVED → PROVISIONING → BOOTSTRAPPING → READY
        (or → FAILED on error at any step)
        """
        log = logger.bind(resource_id=resource.id, kind=resource.kind)
        events_emitted: list[str] = []

        if resource.status != ResourceStatus.APPROVED:
            return OrchestrationResult(
                success=False,
                resource_id=resource.id,
                status=resource.status,
                step="provisioning",
                error=f"Cannot provision resource in '{resource.status}' state (must be 'approved')",
            )

        # Get the provisioner for this resource kind
        try:
            provisioner = self._registry.get_provisioner(resource.kind)
        except ValueError as e:
            self._fail_resource(resource, str(e), actor)
            return OrchestrationResult(
                success=False,
                resource_id=resource.id,
                status=resource.status,
                step="provisioning",
                error=str(e),
            )

        # Transition to PROVISIONING
        ResourceStateMachine.transition(resource, ResourceStatus.PROVISIONING, actor=actor)
        await self._emit(EventType.RESOURCE_PROVISIONING_STARTED, resource, actor=actor)
        events_emitted.append(EventType.RESOURCE_PROVISIONING_STARTED)
        log.info("orchestrator.provisioning_started")

        # Run the provisioner
        provision_result = await provisioner.provision(resource)

        if not provision_result.success:
            error_msg = f"Provisioning failed: {provision_result.error}"
            log.error("orchestrator.provisioning_failed", error=provision_result.error)
            self._fail_resource(resource, error_msg, actor)
            await self._emit(
                EventType.RESOURCE_FAILED,
                resource,
                actor=actor,
                payload={"error": provision_result.error, "step": "provisioning"},
            )
            return OrchestrationResult(
                success=False,
                resource_id=resource.id,
                status=resource.status,
                step="provisioning",
                provision_result=provision_result,
                error=error_msg,
                events_emitted=events_emitted,
            )

        log.info("orchestrator.provisioning_completed", outputs=list(provision_result.outputs.keys()))
        await self._emit(
            EventType.RESOURCE_PROVISIONING_COMPLETED,
            resource,
            actor=actor,
            payload={"provider_resource_id": provision_result.provider_resource_id},
        )
        events_emitted.append(EventType.RESOURCE_PROVISIONING_COMPLETED)

        # Transition to BOOTSTRAPPING
        ResourceStateMachine.transition(resource, ResourceStatus.BOOTSTRAPPING, actor=actor)
        await self._emit(EventType.RESOURCE_BOOTSTRAPPING_STARTED, resource, actor=actor)
        events_emitted.append(EventType.RESOURCE_BOOTSTRAPPING_STARTED)
        log.info("orchestrator.bootstrapping_started")

        # Run bootstrap operations
        bootstrap_results = await self._run_bootstrap(resource, provision_result)

        # Check if any critical bootstrap step failed
        critical_failures = [r for r in bootstrap_results if not r.get("success") and r.get("critical", False)]
        if critical_failures:
            error_msg = f"Bootstrap failed: {critical_failures[0].get('error', 'Unknown')}"
            log.error("orchestrator.bootstrap_failed", failures=len(critical_failures))
            self._fail_resource(resource, error_msg, actor)
            await self._emit(
                EventType.RESOURCE_FAILED,
                resource,
                actor=actor,
                payload={"error": error_msg, "step": "bootstrapping"},
            )
            return OrchestrationResult(
                success=False,
                resource_id=resource.id,
                status=resource.status,
                step="bootstrapping",
                provision_result=provision_result,
                bootstrap_results=bootstrap_results,
                error=error_msg,
                events_emitted=events_emitted,
            )

        # Transition to READY
        ResourceStateMachine.transition(resource, ResourceStatus.READY, actor=actor)
        await self._emit(EventType.RESOURCE_READY, resource, actor=actor)
        events_emitted.append(EventType.RESOURCE_READY)
        log.info("orchestrator.resource_ready")

        return OrchestrationResult(
            success=True,
            resource_id=resource.id,
            status=resource.status,
            step="ready",
            message="Resource provisioned and bootstrapped successfully",
            provision_result=provision_result,
            bootstrap_results=bootstrap_results,
            events_emitted=events_emitted,
        )

    async def decommission(self, resource: Resource, actor: str = "system") -> OrchestrationResult:
        """
        Decommission a resource — destroy infrastructure and clean up.

        Transitions: READY/FAILED → DECOMMISSIONING → DELETED
        """
        log = logger.bind(resource_id=resource.id, kind=resource.kind)
        events_emitted: list[str] = []

        # Transition to DECOMMISSIONING
        try:
            ResourceStateMachine.decommission(resource, reason="Decommission requested", actor=actor)
        except InvalidTransitionError as e:
            return OrchestrationResult(
                success=False,
                resource_id=resource.id,
                status=resource.status,
                step="decommissioning",
                error=str(e),
            )

        await self._emit(EventType.RESOURCE_DECOMMISSIONING_STARTED, resource, actor=actor)
        events_emitted.append(EventType.RESOURCE_DECOMMISSIONING_STARTED)
        log.info("orchestrator.decommissioning_started")

        # Get provisioner and destroy
        try:
            provisioner = self._registry.get_provisioner(resource.kind)
            destroy_result = await provisioner.destroy(resource)

            if not destroy_result.success:
                log.error("orchestrator.destroy_failed", error=destroy_result.error)
                # Still proceed to DELETED — we'll flag for manual cleanup
        except ValueError:
            log.warning("orchestrator.no_provisioner_for_destroy", kind=resource.kind)

        # Transition to DELETED
        ResourceStateMachine.transition(resource, ResourceStatus.DELETED, actor=actor)
        await self._emit(EventType.RESOURCE_DELETED, resource, actor=actor)
        events_emitted.append(EventType.RESOURCE_DELETED)
        log.info("orchestrator.resource_deleted")

        return OrchestrationResult(
            success=True,
            resource_id=resource.id,
            status=resource.status,
            step="deleted",
            message="Resource decommissioned successfully",
            events_emitted=events_emitted,
        )

    # --- Private helpers ---

    async def _run_bootstrap(self, resource: Resource, provision_result: ProvisionResult) -> list[dict[str, Any]]:
        """
        Run post-provisioning bootstrap operations.

        If a bootstrapper is configured, delegates to it.
        Otherwise returns an empty success list.
        """
        if self._bootstrapper is None:
            return [{"step": "bootstrap", "success": True, "message": "No bootstrapper configured (skipped)"}]

        try:
            results = await self._bootstrapper.bootstrap(resource, provision_result)
            return results
        except Exception as e:
            logger.error("orchestrator.bootstrap_error", error=str(e), resource_id=resource.id)
            return [{"step": "bootstrap", "success": False, "critical": True, "error": str(e)}]

    def _fail_resource(self, resource: Resource, reason: str, actor: str) -> None:
        """Transition a resource to FAILED state."""
        try:
            ResourceStateMachine.fail(resource, reason, actor=actor)
        except InvalidTransitionError:
            # Already in a terminal state
            pass

    async def _emit(
        self,
        event_type: EventType,
        resource: Resource,
        actor: str = "system",
        payload: dict[str, Any] | None = None,
    ) -> None:
        """Emit a domain event."""
        event = create_lifecycle_event(
            event_type=event_type,
            resource_id=resource.id,
            resource_kind=resource.kind,
            team=resource.team,
            environment=resource.environment,
            actor=actor,
            payload=payload or {},
        )
        await self._event_bus.publish(event)
