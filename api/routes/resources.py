"""
Resource API routes.

Handles CRUD operations for platform resources.
This is the main API surface that teams interact with.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from api.schema.resources import (
    ComplianceCheckResponse,
    ComplianceResponse,
    CreateResourceRequest,
    EventListResponse,
    EventResponse,
    PillarComplianceResponse,
    ResourceLinksResponse,
    ResourceListResponse,
    ResourceResponse,
    WellArchitectedStatusResponse,
)
from core.events import (
    EventType,
    create_lifecycle_event,
    get_event_bus,
)
from core.models.base import (
    CostTags,
    Environment,
    Resource,
    ResourceKind,
    ResourceMetadata,
    ResourceStatus,
)
from core.policies.validation import validate_resource_request
from core.state_machine import ResourceStateMachine
from well_architected.validator import validate_well_architected

router = APIRouter(prefix="/api/v1/resources", tags=["resources"])

# In-memory resource store (replaced by database in production)
_resources: dict[str, Resource] = {}


def _get_resource_or_404(resource_id: str) -> Resource:
    """Get a resource by ID or raise 404."""
    resource = _resources.get(resource_id)
    if not resource:
        raise HTTPException(status_code=404, detail=f"Resource '{resource_id}' not found")
    return resource


def _build_resource_response(resource: Resource) -> ResourceResponse:
    """Convert a domain Resource to an API response."""
    base_url = "/api/v1/resources"

    # Build spec dict based on resource type
    spec_dict = resource.spec
    if not isinstance(spec_dict, dict):
        spec_dict = resource.spec.model_dump() if hasattr(resource.spec, "model_dump") else {}

    applied_dict = resource.applied_defaults
    if not isinstance(applied_dict, dict):
        applied_dict = (
            resource.applied_defaults.model_dump() if hasattr(resource.applied_defaults, "model_dump") else {}
        )

    return ResourceResponse(
        id=resource.id,
        kind=resource.kind,
        team=resource.team,
        environment=resource.environment,
        region=resource.region,
        size=resource.size,
        status=resource.status,
        well_architected=WellArchitectedStatusResponse(
            security=resource.well_architected.security,
            reliability=resource.well_architected.reliability,
            cost_optimization=resource.well_architected.cost_optimization,
            performance=resource.well_architected.performance,
            operational_excellence=resource.well_architected.operational_excellence,
            sustainability=resource.well_architected.sustainability,
        ),
        applied_defaults=applied_dict,
        spec=spec_dict,
        created_at=resource.created_at,
        updated_at=resource.updated_at,
        ready_at=resource.ready_at,
        estimated_ready_at=resource.created_at + timedelta(minutes=15),
        links=ResourceLinksResponse(
            self_url=f"{base_url}/{resource.id}",
            credentials=f"{base_url}/{resource.id}/credentials",
            events=f"{base_url}/{resource.id}/events",
            compliance=f"{base_url}/{resource.id}/compliance",
            cost=f"{base_url}/{resource.id}/cost",
        ),
    )


@router.post(
    "",
    response_model=ResourceResponse,
    status_code=201,
    summary="Create a new resource",
    description="Request provisioning of a new infrastructure resource. "
    "The resource will be validated against all Well-Architected pillars.",
)
async def create_resource(
    request: Request,
    body: CreateResourceRequest,
) -> ResourceResponse:
    """Create a new resource through the platform."""
    # Build the domain resource
    actor = getattr(request.state, "user", "anonymous")

    resource = Resource(
        kind=body.kind,
        team=body.team,
        environment=body.environment,
        region=body.region,
        size=body.size,
        spec=body.spec,
        metadata=ResourceMetadata(
            created_by=actor,
            cost_tags=CostTags(
                team=body.team,
                environment=body.environment,
                cost_center=body.metadata.cost_center,
                project=body.metadata.project,
            ),
            ttl_hours=body.metadata.ttl_hours,
            notes=body.metadata.notes,
            labels=body.metadata.labels,
        ),
    )

    # Layer 1: Structural validation
    validation_result = validate_resource_request(resource)
    if not validation_result.valid:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "validation_error",
                "message": "Request validation failed",
                "findings": [
                    {"field": f.field, "message": f.message, "code": f.code} for f in validation_result.errors
                ],
            },
        )

    # Layer 2: Well-Architected validation
    wa_result = validate_well_architected(resource)
    if not wa_result.is_compliant and wa_result.overall_status == "non_compliant":
        # Collect failed enforced checks
        failed_checks = []
        for pillar_result in wa_result.pillars.values():
            for check in pillar_result.checks:
                if not check.passed and check.enforced:
                    failed_checks.append(
                        {"pillar": pillar_result.pillar, "check": check.name, "message": check.message}
                    )

        raise HTTPException(
            status_code=422,
            detail={
                "error": "well_architected_violation",
                "message": "Resource does not meet Well-Architected requirements",
                "findings": failed_checks,
            },
        )

    # Transition to VALIDATED
    ResourceStateMachine.transition(resource, ResourceStatus.VALIDATED, actor=actor)

    # Store the resource
    _resources[resource.id] = resource

    # Emit events
    event_bus = get_event_bus()
    await event_bus.publish(
        create_lifecycle_event(
            event_type=EventType.RESOURCE_REQUESTED,
            resource_id=resource.id,
            resource_kind=resource.kind,
            team=resource.team,
            environment=resource.environment,
            actor=actor,
            payload={"size": resource.size, "region": resource.region},
        )
    )
    await event_bus.publish(
        create_lifecycle_event(
            event_type=EventType.RESOURCE_VALIDATED,
            resource_id=resource.id,
            resource_kind=resource.kind,
            team=resource.team,
            environment=resource.environment,
            actor=actor,
        )
    )

    return _build_resource_response(resource)


@router.get(
    "",
    response_model=ResourceListResponse,
    summary="List resources",
    description="List all resources, optionally filtered by team, environment, or status.",
)
async def list_resources(
    team: str | None = Query(None, description="Filter by team"),
    environment: Environment | None = Query(None, description="Filter by environment"),
    status: ResourceStatus | None = Query(None, description="Filter by status"),
    kind: ResourceKind | None = Query(None, description="Filter by resource kind"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
) -> ResourceListResponse:
    """List resources with optional filters."""
    results = list(_resources.values())

    # Apply filters
    if team:
        results = [r for r in results if r.team == team]
    if environment:
        results = [r for r in results if r.environment == environment]
    if status:
        results = [r for r in results if r.status == status]
    if kind:
        results = [r for r in results if r.kind == kind]

    # Paginate
    total = len(results)
    start = (page - 1) * page_size
    end = start + page_size
    page_items = results[start:end]

    return ResourceListResponse(
        items=[_build_resource_response(r) for r in page_items],
        total=total,
        page=page,
        page_size=page_size,
        has_next=end < total,
    )


@router.get(
    "/{resource_id}",
    response_model=ResourceResponse,
    summary="Get a resource",
    description="Get details of a specific resource by ID.",
)
async def get_resource(resource_id: str) -> ResourceResponse:
    """Get a single resource by ID."""
    resource = _get_resource_or_404(resource_id)
    return _build_resource_response(resource)


@router.delete(
    "/{resource_id}",
    status_code=202,
    summary="Decommission a resource",
    description="Begin decommissioning a resource. The resource will be cleaned up asynchronously.",
)
async def delete_resource(request: Request, resource_id: str) -> dict[str, Any]:
    """Decommission a resource."""
    resource = _get_resource_or_404(resource_id)
    actor = getattr(request.state, "user", "anonymous")

    if resource.status in (ResourceStatus.DELETED, ResourceStatus.DECOMMISSIONING):
        raise HTTPException(
            status_code=409,
            detail=f"Resource is already in '{resource.status}' state",
        )

    # Transition to decommissioning — only valid from READY or FAILED states
    from core.state_machine import InvalidTransitionError

    try:
        ResourceStateMachine.decommission(resource, reason="User requested decommission", actor=actor)
    except InvalidTransitionError as err:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot decommission resource in '{resource.status}' state. "
            f"Resource must be in 'ready' or 'failed' state.",
        ) from err

    # Emit event
    event_bus = get_event_bus()
    await event_bus.publish(
        create_lifecycle_event(
            event_type=EventType.RESOURCE_DECOMMISSIONING_STARTED,
            resource_id=resource.id,
            resource_kind=resource.kind,
            team=resource.team,
            environment=resource.environment,
            actor=actor,
        )
    )

    return {
        "id": resource.id,
        "status": resource.status,
        "message": "Resource decommissioning initiated",
    }


@router.get(
    "/{resource_id}/compliance",
    response_model=ComplianceResponse,
    summary="Get compliance status",
    description="Get the Well-Architected compliance status for a resource.",
)
async def get_compliance(resource_id: str) -> ComplianceResponse:
    """Get Well-Architected compliance for a resource."""
    resource = _get_resource_or_404(resource_id)

    # Run compliance check
    wa_result = validate_well_architected(resource)

    pillars: dict[str, PillarComplianceResponse] = {}
    for pillar_name, pillar_result in wa_result.pillars.items():
        findings = [
            ComplianceCheckResponse(
                check=check.name,
                passed=check.passed,
                message=check.message,
                severity=check.severity,
                remediation=check.remediation,
            )
            for check in pillar_result.checks
            if not check.passed
        ]
        pillars[pillar_name] = PillarComplianceResponse(
            status=pillar_result.status,
            checks_passed=pillar_result.checks_passed,
            checks_total=pillar_result.checks_total,
            findings=findings,
        )

    return ComplianceResponse(
        resource_id=resource.id,
        overall_status=wa_result.overall_status,
        last_scanned_at=datetime.now(UTC),
        pillars=pillars,
    )


@router.get(
    "/{resource_id}/events",
    response_model=EventListResponse,
    summary="Get resource events",
    description="Get the event history for a resource.",
)
async def get_resource_events(
    resource_id: str,
    limit: int = Query(50, ge=1, le=200),
) -> EventListResponse:
    """Get events for a resource."""
    _get_resource_or_404(resource_id)  # Verify resource exists

    event_bus = get_event_bus()
    events = event_bus.get_events(resource_id=resource_id, limit=limit)

    return EventListResponse(
        resource_id=resource_id,
        events=[
            EventResponse(
                id=e.id,
                type=e.type,
                timestamp=e.timestamp,
                actor=e.actor,
                payload=e.payload,
            )
            for e in events
        ],
        total=len(events),
    )
