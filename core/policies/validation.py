"""
Request validation policies.

Validates incoming resource requests for correctness, completeness,
and basic sanity checks before they enter the state machine.

This is Layer 1 validation — structural correctness.
Well-Architected pillar enforcement is a separate concern (Layer 2).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from core.models.base import Environment, Resource, ResourceKind, ResourceSize


class ValidationSeverity(StrEnum):
    """Severity of a validation finding."""

    ERROR = "error"  # Blocks the request
    WARNING = "warning"  # Allowed but flagged
    INFO = "info"  # Informational


class ValidationFinding(BaseModel):
    """A single validation finding."""

    field: str
    message: str
    severity: ValidationSeverity
    code: str  # Machine-readable error code


class ValidationResult(BaseModel):
    """Result of validating a resource request."""

    valid: bool
    findings: list[ValidationFinding] = Field(default_factory=list)
    resource_kind: ResourceKind | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def errors(self) -> list[ValidationFinding]:
        return [f for f in self.findings if f.severity == ValidationSeverity.ERROR]

    @property
    def warnings(self) -> list[ValidationFinding]:
        return [f for f in self.findings if f.severity == ValidationSeverity.WARNING]


# --- Allowed values ---

ALLOWED_REGIONS = {
    "us-east-1",
    "us-east-2",
    "us-west-1",
    "us-west-2",
    "eu-west-1",
    "eu-west-2",
    "eu-central-1",
    "ap-southeast-1",
    "ap-southeast-2",
    "ap-northeast-1",
}

MAX_TEAM_NAME_LENGTH = 64
MIN_TEAM_NAME_LENGTH = 2


def validate_resource_request(resource: Resource) -> ValidationResult:
    """
    Validate a resource request for structural correctness.

    Checks:
    - Required fields are present and non-empty
    - Field values are within allowed ranges
    - Team name is valid
    - Region is supported
    - Size is appropriate for environment
    """
    findings: list[ValidationFinding] = []

    # Team validation
    if not resource.team or len(resource.team.strip()) < MIN_TEAM_NAME_LENGTH:
        findings.append(
            ValidationFinding(
                field="team",
                message=f"Team name must be at least {MIN_TEAM_NAME_LENGTH} characters",
                severity=ValidationSeverity.ERROR,
                code="TEAM_NAME_TOO_SHORT",
            )
        )

    if resource.team and len(resource.team) > MAX_TEAM_NAME_LENGTH:
        findings.append(
            ValidationFinding(
                field="team",
                message=f"Team name must not exceed {MAX_TEAM_NAME_LENGTH} characters",
                severity=ValidationSeverity.ERROR,
                code="TEAM_NAME_TOO_LONG",
            )
        )

    # Region validation
    if resource.region not in ALLOWED_REGIONS:
        findings.append(
            ValidationFinding(
                field="region",
                message=f"Region '{resource.region}' is not supported. Allowed: {sorted(ALLOWED_REGIONS)}",
                severity=ValidationSeverity.ERROR,
                code="UNSUPPORTED_REGION",
            )
        )

    # Size vs environment warnings
    if resource.environment == Environment.DEVELOPMENT and resource.size in (ResourceSize.LARGE, ResourceSize.XLARGE):
        findings.append(
            ValidationFinding(
                field="size",
                message="Large/XLarge resources in development environment — "
                "consider using smaller sizes to reduce cost",
                severity=ValidationSeverity.WARNING,
                code="OVERSIZED_FOR_ENV",
            )
        )

    # Production must have cost center
    if resource.environment == Environment.PRODUCTION and not resource.metadata.cost_tags.cost_center:
        findings.append(
            ValidationFinding(
                field="metadata.cost_tags.cost_center",
                message="Cost center is required for production resources",
                severity=ValidationSeverity.ERROR,
                code="MISSING_COST_CENTER",
            )
        )

    # TTL enforcement for non-production
    if resource.environment != Environment.PRODUCTION and resource.metadata.ttl_hours is None:
        findings.append(
            ValidationFinding(
                field="metadata.ttl_hours",
                message="Non-production resources require a TTL. Default of 72 hours will be applied.",
                severity=ValidationSeverity.WARNING,
                code="MISSING_TTL_NON_PROD",
            )
        )

    is_valid = not any(f.severity == ValidationSeverity.ERROR for f in findings)

    return ValidationResult(
        valid=is_valid,
        findings=findings,
        resource_kind=resource.kind,
    )
