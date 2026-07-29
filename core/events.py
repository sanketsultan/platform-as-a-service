"""
Domain events for the platform.

Every mutation in the system emits an event. Events are the backbone of:
- Audit trail (who did what, when)
- Async orchestration (provisioner reacts to "approved" events)
- Notifications (teams get notified on state changes)
- Observability (metrics derived from event streams)

Events are published to an event bus (in-memory for local dev, Kafka/SNS for production).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class EventType(StrEnum):
    """All domain event types emitted by the platform."""

    # Resource lifecycle events
    RESOURCE_REQUESTED = "resource.requested"
    RESOURCE_VALIDATED = "resource.validated"
    RESOURCE_APPROVED = "resource.approved"
    RESOURCE_PROVISIONING_STARTED = "resource.provisioning.started"
    RESOURCE_PROVISIONING_COMPLETED = "resource.provisioning.completed"
    RESOURCE_BOOTSTRAPPING_STARTED = "resource.bootstrapping.started"
    RESOURCE_BOOTSTRAPPING_COMPLETED = "resource.bootstrapping.completed"
    RESOURCE_READY = "resource.ready"
    RESOURCE_UPDATE_STARTED = "resource.update.started"
    RESOURCE_UPDATE_COMPLETED = "resource.update.completed"
    RESOURCE_DECOMMISSIONING_STARTED = "resource.decommissioning.started"
    RESOURCE_DELETED = "resource.deleted"
    RESOURCE_FAILED = "resource.failed"

    # Policy events
    POLICY_VALIDATION_PASSED = "policy.validation.passed"
    POLICY_VALIDATION_FAILED = "policy.validation.failed"
    POLICY_OVERRIDE_REQUESTED = "policy.override.requested"
    POLICY_OVERRIDE_APPROVED = "policy.override.approved"

    # Compliance events
    COMPLIANCE_CHECK_PASSED = "compliance.check.passed"
    COMPLIANCE_CHECK_FAILED = "compliance.check.failed"
    COMPLIANCE_DRIFT_DETECTED = "compliance.drift.detected"
    COMPLIANCE_REMEDIATION_STARTED = "compliance.remediation.started"

    # Cost events
    COST_BUDGET_WARNING = "cost.budget.warning"
    COST_BUDGET_EXCEEDED = "cost.budget.exceeded"
    COST_TTL_EXPIRING = "cost.ttl.expiring"
    COST_TTL_EXPIRED = "cost.ttl.expired"
    COST_IDLE_RESOURCE_DETECTED = "cost.idle_resource.detected"

    # Security events
    SECURITY_VULNERABILITY_DETECTED = "security.vulnerability.detected"
    SECURITY_ACCESS_GRANTED = "security.access.granted"
    SECURITY_ACCESS_REVOKED = "security.access.revoked"


class DomainEvent(BaseModel):
    """
    Base domain event.

    All events carry enough context to be processed independently
    (no need to look up additional state).
    """

    id: str = Field(default_factory=lambda: f"evt-{uuid.uuid4().hex[:16]}")
    type: EventType
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # Source context
    resource_id: str | None = None
    resource_kind: str | None = None
    team: str | None = None
    environment: str | None = None

    # Actor
    actor: str = "system"

    # Payload — event-type-specific data
    payload: dict[str, Any] = Field(default_factory=dict)

    # Correlation — for tracing event chains
    correlation_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    causation_id: str | None = None  # ID of the event that caused this one


# --- Event Bus Interface ---


class EventHandler:
    """Base class for event handlers (subscribers)."""

    async def handle(self, event: DomainEvent) -> None:
        """Process a domain event. Override in subclasses."""
        raise NotImplementedError


class EventBus:
    """
    In-process event bus for local development and testing.

    In production, this would be backed by Kafka, SNS/SQS, or similar.
    The interface stays the same — handlers subscribe to event types and
    get called when matching events are published.
    """

    def __init__(self) -> None:
        self._handlers: dict[EventType, list[EventHandler]] = {}
        self._global_handlers: list[EventHandler] = []
        self._event_log: list[DomainEvent] = []

    def subscribe(self, event_type: EventType, handler: EventHandler) -> None:
        """Subscribe a handler to a specific event type."""
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)

    def subscribe_all(self, handler: EventHandler) -> None:
        """Subscribe a handler to all events (useful for audit logging)."""
        self._global_handlers.append(handler)

    async def publish(self, event: DomainEvent) -> None:
        """
        Publish an event to all subscribed handlers.

        Events are processed sequentially in dev. In production,
        they'd be published to a message broker for async processing.
        """
        # Always log the event
        self._event_log.append(event)

        # Notify type-specific handlers
        handlers = self._handlers.get(event.type, [])
        for handler in handlers:
            await handler.handle(event)

        # Notify global handlers
        for handler in self._global_handlers:
            await handler.handle(event)

    async def publish_many(self, events: list[DomainEvent]) -> None:
        """Publish multiple events in order."""
        for event in events:
            await self.publish(event)

    def get_events(
        self,
        resource_id: str | None = None,
        event_type: EventType | None = None,
        limit: int = 100,
    ) -> list[DomainEvent]:
        """Query the event log (dev/test only — production uses a real store)."""
        results = self._event_log

        if resource_id:
            results = [e for e in results if e.resource_id == resource_id]
        if event_type:
            results = [e for e in results if e.type == event_type]

        return results[-limit:]

    def clear(self) -> None:
        """Clear event log (for testing)."""
        self._event_log.clear()


# --- Event Factory ---


def create_lifecycle_event(
    event_type: EventType,
    resource_id: str,
    resource_kind: str,
    team: str,
    environment: str,
    actor: str = "system",
    payload: dict[str, Any] | None = None,
    correlation_id: str | None = None,
    causation_id: str | None = None,
) -> DomainEvent:
    """Factory for creating resource lifecycle events with consistent structure."""
    return DomainEvent(
        type=event_type,
        resource_id=resource_id,
        resource_kind=resource_kind,
        team=team,
        environment=environment,
        actor=actor,
        payload=payload or {},
        correlation_id=correlation_id or uuid.uuid4().hex,
        causation_id=causation_id,
    )


# Singleton event bus instance — replaced in tests
_default_event_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    """Get or create the default event bus instance."""
    global _default_event_bus  # noqa: PLW0603
    if _default_event_bus is None:
        _default_event_bus = EventBus()
    return _default_event_bus


def set_event_bus(bus: EventBus) -> None:
    """Replace the default event bus (for testing)."""
    global _default_event_bus  # noqa: PLW0603
    _default_event_bus = bus
