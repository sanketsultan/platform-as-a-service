"""
Resource lifecycle state machine.

Manages valid state transitions for all platform resources.
States: requested → validated → approved → provisioning → bootstrapping → ready
                                                                          → updating → ready
                                                                          → decommissioning → deleted
Any state can transition to → failed (on error)

The state machine is event-driven — each transition emits a domain event
that downstream systems (provisioners, bootstrap, day2) can react to.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from core.models.base import Resource, ResourceStatus

# Valid state transitions — maps current state to allowed next states
VALID_TRANSITIONS: dict[ResourceStatus, set[ResourceStatus]] = {
    ResourceStatus.REQUESTED: {
        ResourceStatus.VALIDATED,
        ResourceStatus.FAILED,
    },
    ResourceStatus.VALIDATED: {
        ResourceStatus.APPROVED,
        ResourceStatus.FAILED,
    },
    ResourceStatus.APPROVED: {
        ResourceStatus.PROVISIONING,
        ResourceStatus.FAILED,
    },
    ResourceStatus.PROVISIONING: {
        ResourceStatus.BOOTSTRAPPING,
        ResourceStatus.FAILED,
    },
    ResourceStatus.BOOTSTRAPPING: {
        ResourceStatus.READY,
        ResourceStatus.FAILED,
    },
    ResourceStatus.READY: {
        ResourceStatus.UPDATING,
        ResourceStatus.DECOMMISSIONING,
    },
    ResourceStatus.UPDATING: {
        ResourceStatus.READY,
        ResourceStatus.FAILED,
    },
    ResourceStatus.DECOMMISSIONING: {
        ResourceStatus.DELETED,
        ResourceStatus.FAILED,
    },
    ResourceStatus.DELETED: set(),  # Terminal state
    ResourceStatus.FAILED: {
        # Failed resources can be retried from the beginning or decommissioned
        ResourceStatus.REQUESTED,
        ResourceStatus.DECOMMISSIONING,
    },
}


class InvalidTransitionError(Exception):
    """Raised when an invalid state transition is attempted."""

    def __init__(self, resource_id: str, current: ResourceStatus, target: ResourceStatus):
        self.resource_id = resource_id
        self.current = current
        self.target = target
        super().__init__(
            f"Invalid transition for resource '{resource_id}': "
            f"cannot move from '{current}' to '{target}'. "
            f"Valid transitions from '{current}': {VALID_TRANSITIONS.get(current, set())}"
        )


@dataclass
class TransitionResult:
    """Result of a state transition attempt."""

    success: bool
    resource_id: str
    previous_status: ResourceStatus
    new_status: ResourceStatus
    timestamp: datetime
    error: str | None = None
    metadata: dict[str, Any] | None = None


class ResourceStateMachine:
    """
    Manages lifecycle state transitions for platform resources.

    Responsibilities:
    - Validates that transitions are allowed
    - Applies the transition to the resource
    - Returns a result that can be used to emit events

    This is a pure domain service — no I/O, no side effects beyond
    mutating the resource passed in.
    """

    @staticmethod
    def can_transition(resource: Resource, target: ResourceStatus) -> bool:
        """Check if a transition is valid without applying it."""
        allowed = VALID_TRANSITIONS.get(resource.status, set())
        return target in allowed

    @staticmethod
    def get_valid_transitions(resource: Resource) -> set[ResourceStatus]:
        """Get all valid next states for the resource's current state."""
        return VALID_TRANSITIONS.get(resource.status, set())

    @staticmethod
    def transition(
        resource: Resource,
        target: ResourceStatus,
        reason: str | None = None,
        actor: str = "system",
    ) -> TransitionResult:
        """
        Attempt to transition a resource to a new state.

        Args:
            resource: The resource to transition.
            target: The desired new state.
            reason: Optional reason for the transition (useful for audit).
            actor: Who/what initiated the transition.

        Returns:
            TransitionResult with success/failure and metadata.

        Raises:
            InvalidTransitionError if the transition is not allowed.
        """
        if not ResourceStateMachine.can_transition(resource, target):
            raise InvalidTransitionError(resource.id, resource.status, target)

        previous = resource.status
        now = datetime.now(UTC)

        # Apply the transition on the resource
        resource.transition_to(target)

        return TransitionResult(
            success=True,
            resource_id=resource.id,
            previous_status=previous,
            new_status=target,
            timestamp=now,
            metadata={
                "reason": reason,
                "actor": actor,
                "kind": resource.kind,
                "team": resource.team,
                "environment": resource.environment,
            },
        )

    @staticmethod
    def fail(
        resource: Resource,
        error_message: str,
        actor: str = "system",
    ) -> TransitionResult:
        """
        Convenience method to transition a resource to FAILED state.

        Can be called from any non-terminal state.
        """
        return ResourceStateMachine.transition(
            resource=resource,
            target=ResourceStatus.FAILED,
            reason=error_message,
            actor=actor,
        )

    @staticmethod
    def retry(
        resource: Resource,
        actor: str = "system",
    ) -> TransitionResult:
        """
        Retry a failed resource — moves it back to REQUESTED for re-processing.

        Only valid from FAILED state.
        """
        if resource.status != ResourceStatus.FAILED:
            raise InvalidTransitionError(resource.id, resource.status, ResourceStatus.REQUESTED)

        return ResourceStateMachine.transition(
            resource=resource,
            target=ResourceStatus.REQUESTED,
            reason="Retry after failure",
            actor=actor,
        )

    @staticmethod
    def decommission(
        resource: Resource,
        reason: str = "Decommission requested",
        actor: str = "system",
    ) -> TransitionResult:
        """
        Begin decommissioning a resource.

        Valid from READY or FAILED states.
        """
        return ResourceStateMachine.transition(
            resource=resource,
            target=ResourceStatus.DECOMMISSIONING,
            reason=reason,
            actor=actor,
        )


# Lifecycle stage groupings — useful for queries and dashboards
ACTIVE_STATES = {
    ResourceStatus.REQUESTED,
    ResourceStatus.VALIDATED,
    ResourceStatus.APPROVED,
    ResourceStatus.PROVISIONING,
    ResourceStatus.BOOTSTRAPPING,
    ResourceStatus.READY,
    ResourceStatus.UPDATING,
}

TERMINAL_STATES = {
    ResourceStatus.DELETED,
}

IN_PROGRESS_STATES = {
    ResourceStatus.PROVISIONING,
    ResourceStatus.BOOTSTRAPPING,
    ResourceStatus.UPDATING,
    ResourceStatus.DECOMMISSIONING,
}

HEALTHY_STATES = {
    ResourceStatus.READY,
}
