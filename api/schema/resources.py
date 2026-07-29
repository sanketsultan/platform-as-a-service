"""
API request/response schemas for resource operations.

These are the Pydantic models that define the API contract.
They are separate from domain models — API schemas handle serialization,
validation of user input, and response formatting.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from core.models.base import Environment, ResourceKind, ResourceSize, ResourceStatus

# --- Request Schemas ---


class CostTagsRequest(BaseModel):
    """Cost allocation tags in a resource request."""

    team: str | None = None  # Derived from top-level team if not provided
    environment: str | None = None  # Derived from top-level environment
    cost_center: str | None = None
    project: str | None = None


class ResourceMetadataRequest(BaseModel):
    """Metadata in a resource request."""

    cost_center: str | None = None
    project: str | None = None
    ttl_hours: int | None = None
    notes: str | None = None
    labels: dict[str, str] = Field(default_factory=dict)


class CreateResourceRequest(BaseModel):
    """Request body for creating a new resource."""

    kind: ResourceKind
    team: str
    environment: Environment
    region: str = "us-east-1"
    size: ResourceSize = ResourceSize.MEDIUM
    spec: dict[str, Any] = Field(default_factory=dict)
    metadata: ResourceMetadataRequest = Field(default_factory=ResourceMetadataRequest)

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "kind": "KubernetesCluster",
                    "team": "payments",
                    "environment": "production",
                    "region": "us-east-1",
                    "size": "medium",
                    "spec": {
                        "kubernetes_version": "1.29",
                        "addons": ["ingress-nginx", "cert-manager", "external-dns"],
                    },
                    "metadata": {"cost_center": "eng-001", "project": "payments-v2"},
                }
            ]
        }
    }


class UpdateResourceRequest(BaseModel):
    """Request body for updating an existing resource."""

    size: ResourceSize | None = None
    spec: dict[str, Any] | None = None
    metadata: ResourceMetadataRequest | None = None


# --- Response Schemas ---


class WellArchitectedStatusResponse(BaseModel):
    """Well-Architected compliance summary in responses."""

    security: str = "enforced"
    reliability: str = "enforced"
    cost_optimization: str = "enforced"
    performance: str = "enforced"
    operational_excellence: str = "enforced"
    sustainability: str = "enforced"


class ResourceLinksResponse(BaseModel):
    """HATEOAS links for a resource."""

    self_url: str = Field(alias="self")
    credentials: str | None = None
    events: str
    compliance: str
    cost: str

    model_config = {"populate_by_name": True}


class ResourceResponse(BaseModel):
    """Response body for a single resource."""

    id: str
    kind: ResourceKind
    team: str
    environment: Environment
    region: str
    size: ResourceSize
    status: ResourceStatus
    well_architected: WellArchitectedStatusResponse
    applied_defaults: dict[str, Any] = Field(default_factory=dict)
    spec: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    ready_at: datetime | None = None
    estimated_ready_at: datetime | None = None
    links: ResourceLinksResponse | None = None

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "id": "clstr-a1b2c3d4",
                    "kind": "KubernetesCluster",
                    "team": "payments",
                    "environment": "production",
                    "status": "validated",
                    "region": "us-east-1",
                    "size": "medium",
                    "well_architected": {
                        "security": "enforced",
                        "reliability": "enforced",
                        "cost_optimization": "enforced",
                        "performance": "enforced",
                        "operational_excellence": "enforced",
                        "sustainability": "enforced",
                    },
                    "applied_defaults": {
                        "multi_az": True,
                        "encryption_at_rest": True,
                        "encryption_in_transit": True,
                    },
                }
            ]
        }
    }


class ResourceListResponse(BaseModel):
    """Paginated list of resources."""

    items: list[ResourceResponse]
    total: int
    page: int = 1
    page_size: int = 20
    has_next: bool = False


# --- Compliance Response ---


class ComplianceCheckResponse(BaseModel):
    """A single compliance check result."""

    check: str
    passed: bool
    message: str
    severity: str = "high"
    remediation: str | None = None


class PillarComplianceResponse(BaseModel):
    """Compliance status for a single pillar."""

    status: str
    checks_passed: int
    checks_total: int
    findings: list[ComplianceCheckResponse] = Field(default_factory=list)


class ComplianceResponse(BaseModel):
    """Full compliance report for a resource."""

    resource_id: str
    overall_status: str
    last_scanned_at: datetime
    pillars: dict[str, PillarComplianceResponse]


# --- Event Response ---


class EventResponse(BaseModel):
    """A domain event in API responses."""

    id: str
    type: str
    timestamp: datetime
    actor: str
    payload: dict[str, Any] = Field(default_factory=dict)


class EventListResponse(BaseModel):
    """List of events for a resource."""

    resource_id: str
    events: list[EventResponse]
    total: int


# --- Error Responses ---


class ErrorDetail(BaseModel):
    """A single error detail."""

    field: str | None = None
    message: str
    code: str


class ErrorResponse(BaseModel):
    """Standard error response."""

    error: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)
    request_id: str | None = None


class ValidationErrorResponse(BaseModel):
    """Validation error response with field-level details."""

    error: str = "validation_error"
    message: str = "Request validation failed"
    findings: list[ErrorDetail] = Field(default_factory=list)
    request_id: str | None = None
