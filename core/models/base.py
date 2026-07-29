"""Base resource model — all provisioned resources inherit from this."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ResourceKind(StrEnum):
    """Supported resource types in the service catalog."""

    KUBERNETES_CLUSTER = "KubernetesCluster"
    DATABASE = "Database"
    NETWORK = "Network"
    STORAGE = "Storage"
    CACHE = "Cache"
    MESSAGE_QUEUE = "MessageQueue"


class Environment(StrEnum):
    """Deployment environment tiers with different compliance levels."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class ResourceSize(StrEnum):
    """T-shirt sizing for resources — maps to provider-specific instance types."""

    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"
    XLARGE = "xlarge"


class ResourceStatus(StrEnum):
    """Lifecycle states for a resource — managed by the state machine."""

    REQUESTED = "requested"
    VALIDATED = "validated"
    APPROVED = "approved"
    PROVISIONING = "provisioning"
    BOOTSTRAPPING = "bootstrapping"
    READY = "ready"
    UPDATING = "updating"
    DECOMMISSIONING = "decommissioning"
    DELETED = "deleted"
    FAILED = "failed"


class WellArchitectedStatus(BaseModel):
    """Compliance status for all six Well-Architected pillars."""

    security: str = "enforced"
    reliability: str = "enforced"
    cost_optimization: str = "enforced"
    performance: str = "enforced"
    operational_excellence: str = "enforced"
    sustainability: str = "enforced"


class CostTags(BaseModel):
    """Mandatory cost allocation tags — enforced by policy engine."""

    team: str
    environment: str
    cost_center: str | None = None
    project: str | None = None
    managed_by: str = "platform"


class ResourceMetadata(BaseModel):
    """Metadata attached to every resource for observability and governance."""

    created_by: str
    cost_tags: CostTags
    ttl_hours: int | None = None  # None = no expiry (production only)
    notes: str | None = None
    labels: dict[str, str] = Field(default_factory=dict)


class Resource(BaseModel):
    """
    Base resource entity.

    Every resource provisioned through the platform extends this model.
    Contains identity, lifecycle state, ownership, compliance status, and audit info.
    """

    id: str = Field(default_factory=lambda: f"res-{uuid.uuid4().hex[:12]}")
    kind: ResourceKind
    team: str
    environment: Environment
    region: str
    size: ResourceSize = ResourceSize.MEDIUM
    status: ResourceStatus = ResourceStatus.REQUESTED

    # Well-Architected compliance
    well_architected: WellArchitectedStatus = Field(default_factory=WellArchitectedStatus)

    # Metadata & governance
    metadata: ResourceMetadata

    # Spec — resource-type-specific configuration (overridden in subclasses)
    spec: dict[str, Any] = Field(default_factory=dict)

    # Applied defaults — filled in by the policy engine after validation
    applied_defaults: dict[str, Any] = Field(default_factory=dict)

    # Timestamps
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    ready_at: datetime | None = None
    deleted_at: datetime | None = None

    # Audit
    status_history: list[dict[str, Any]] = Field(default_factory=list)

    def transition_to(self, new_status: ResourceStatus) -> None:
        """Record a status transition with timestamp."""
        self.status_history.append(
            {
                "from": self.status,
                "to": new_status,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        self.status = new_status
        self.updated_at = datetime.now(UTC)

        if new_status == ResourceStatus.READY:
            self.ready_at = datetime.now(UTC)
        elif new_status == ResourceStatus.DELETED:
            self.deleted_at = datetime.now(UTC)
