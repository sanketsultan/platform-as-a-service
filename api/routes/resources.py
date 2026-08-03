"""
Resource API routes — with RBAC enforcement.

Permission model:
- Users: create (own team), list/get (own team), provision (own team), delete (own team, dev only)
- Admins: all user permissions + approve/reject + view all teams + delete any
- Platform-admins: full access to everything
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from api.dependencies import get_current_user, require_admin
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
from bootstrap import create_default_bootstrapper
from core.events import get_event_bus
from core.models.base import (
    CostTags,
    Environment,
    Resource,
    ResourceKind,
    ResourceMetadata,
    ResourceStatus,
)
from core.orchestrator import ResourceOrchestrator
from core.rbac import UserContext
from provisioners.base import create_default_registry
from well_architected.validator import validate_well_architected

router = APIRouter(prefix="/api/v1/resources", tags=["resources"])

# In-memory resource store (replaced by database in production)
_resources: dict[str, Resource] = {}


def _get_orchestrator() -> ResourceOrchestrator:
    """Get or create the resource orchestrator."""
    registry = create_default_registry()
    bootstrapper = create_default_bootstrapper()
    return ResourceOrchestrator(
        provisioner_registry=registry,
        event_bus=get_event_bus(),
        bootstrapper=bootstrapper,
    )


def _get_resource_or_404(resource_id: str) -> Resource:
    """Get a resource by ID or raise 404."""
    resource = _resources.get(resource_id)
    if not resource:
        raise HTTPException(status_code=404, detail=f"Resource '{resource_id}' not found")
    return resource


def _enforce_team_access(user_ctx: UserContext, resource: Resource) -> None:
    """Raise 403 if user can't access this resource's team."""
    if not user_ctx.can_access_team(resource.team):
        raise HTTPException(
            status_code=403,
            detail=f"You don't have access to team '{resource.team}' resources",
        )


def _build_resource_response(resource: Resource) -> ResourceResponse:
    """Convert a domain Resource to an API response."""
    base_url = "/api/v1/resources"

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


# --- Endpoints ---


@router.post(
    "",
    response_model=ResourceResponse,
    status_code=201,
    summary="Create a new resource",
    description="Request provisioning of a new infrastructure resource. "
    "Users can only create resources for their own team.",
)
async def create_resource(
    request: Request,
    body: CreateResourceRequest,
    user_ctx: UserContext = Depends(get_current_user),
) -> ResourceResponse:
    """Create a new resource — users can only create for their own team."""
    # Users can only create for their own team; admins can create for any team
    if not user_ctx.is_admin and body.team != user_ctx.team:
        raise HTTPException(
            status_code=403,
            detail=f"You can only create resources for your team ('{user_ctx.team}'). "
            f"Requested team: '{body.team}'",
        )

    resource = Resource(
        kind=body.kind,
        team=body.team,
        environment=body.environment,
        region=body.region,
        size=body.size,
        spec=body.spec,
        metadata=ResourceMetadata(
            created_by=user_ctx.user,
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

    orchestrator = _get_orchestrator()
    existing = list(_resources.values())
    result = await orchestrator.submit_request(resource, existing_resources=existing, actor=user_ctx.user)

    if not result.success:
        if result.step == "validation":
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "validation_error",
                    "message": "Request validation failed",
                    "findings": [
                        {"field": f.field, "message": f.message, "code": f.code}
                        for f in (result.validation_result.errors if result.validation_result else [])
                    ],
                },
            )
        if result.step == "well_architected":
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "well_architected_violation",
                    "message": "Resource does not meet Well-Architected requirements",
                    "details": result.error,
                },
            )
        if result.step == "quota":
            raise HTTPException(status_code=429, detail={"error": "quota_exceeded", "message": result.error})
        raise HTTPException(status_code=422, detail={"error": "request_failed", "message": result.error})

    _resources[resource.id] = resource
    return _build_resource_response(resource)


@router.post(
    "/{resource_id}/approve",
    response_model=ResourceResponse,
    summary="Approve a resource (admin only)",
    description="Manually approve a resource. Requires admin or platform-admin role.",
)
async def approve_resource(
    resource_id: str,
    user_ctx: UserContext = Depends(require_admin),
) -> ResourceResponse:
    """Approve a resource — admin only."""
    resource = _get_resource_or_404(resource_id)

    orchestrator = _get_orchestrator()
    result = await orchestrator.approve(resource, actor=user_ctx.user)

    if not result.success:
        raise HTTPException(status_code=409, detail=result.error)

    return _build_resource_response(resource)


@router.post(
    "/{resource_id}/reject",
    status_code=200,
    summary="Reject a resource (admin only)",
    description="Reject a resource request with a reason. Requires admin role.",
)
async def reject_resource(
    resource_id: str,
    reason: str = Query(..., description="Reason for rejection"),
    user_ctx: UserContext = Depends(require_admin),
) -> dict[str, Any]:
    """Reject a resource — admin only. Transitions to FAILED."""
    resource = _get_resource_or_404(resource_id)

    if resource.status != ResourceStatus.VALIDATED:
        raise HTTPException(
            status_code=409,
            detail=f"Can only reject resources in 'validated' state. Current: '{resource.status}'",
        )

    from core.state_machine import ResourceStateMachine

    ResourceStateMachine.fail(resource, reason=f"Rejected by {user_ctx.user}: {reason}", actor=user_ctx.user)

    return {
        "id": resource.id,
        "status": resource.status,
        "message": f"Resource rejected by {user_ctx.user}",
        "reason": reason,
    }


@router.post(
    "/{resource_id}/provision",
    status_code=202,
    summary="Start provisioning",
    description="Trigger provisioning for an approved resource. Users can provision their team's resources.",
)
async def provision_resource(
    resource_id: str,
    user_ctx: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Start provisioning — users for own team, admins for any."""
    resource = _get_resource_or_404(resource_id)
    _enforce_team_access(user_ctx, resource)

    orchestrator = _get_orchestrator()
    result = await orchestrator.start_provisioning(resource, actor=user_ctx.user)

    if not result.success:
        raise HTTPException(
            status_code=409,
            detail={"error": "provisioning_failed", "message": result.error, "step": result.step},
        )

    return {
        "id": resource.id,
        "status": resource.status,
        "message": result.message,
        "bootstrap_results": result.bootstrap_results,
    }


@router.get(
    "",
    response_model=ResourceListResponse,
    summary="List resources",
    description="Users see only their team's resources. Admins see all.",
)
async def list_resources(
    user_ctx: UserContext = Depends(get_current_user),
    team: str | None = Query(None, description="Filter by team (admin only for other teams)"),
    environment: Environment | None = Query(None, description="Filter by environment"),
    status: ResourceStatus | None = Query(None, description="Filter by status"),
    kind: ResourceKind | None = Query(None, description="Filter by resource kind"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
) -> ResourceListResponse:
    """List resources — team-scoped for users, all for admins."""
    results = list(_resources.values())

    # Team scoping: users can only see their own team
    if not user_ctx.is_admin:
        results = [r for r in results if r.team == user_ctx.team]
    elif team:
        results = [r for r in results if r.team == team]

    # Apply other filters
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
    "/pending",
    response_model=ResourceListResponse,
    summary="List pending approvals (admin only)",
    description="List all resources waiting for manual approval.",
)
async def list_pending_approvals(
    user_ctx: UserContext = Depends(require_admin),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> ResourceListResponse:
    """Admin approval queue — all resources in VALIDATED state."""
    pending = [r for r in _resources.values() if r.status == ResourceStatus.VALIDATED]

    total = len(pending)
    start = (page - 1) * page_size
    end = start + page_size
    page_items = pending[start:end]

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
    description="Get details of a specific resource. Users can only view their team's resources.",
)
async def get_resource(
    resource_id: str,
    user_ctx: UserContext = Depends(get_current_user),
) -> ResourceResponse:
    """Get a resource — team-scoped for users."""
    resource = _get_resource_or_404(resource_id)
    _enforce_team_access(user_ctx, resource)
    return _build_resource_response(resource)


@router.delete(
    "/{resource_id}",
    status_code=202,
    summary="Decommission a resource",
    description="Users can decommission their team's dev resources. Admins can decommission any.",
)
async def delete_resource(
    resource_id: str,
    user_ctx: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Decommission — users only dev resources, admins any."""
    resource = _get_resource_or_404(resource_id)

    # Authorization check
    if not user_ctx.can_delete_resource(resource.team, resource.environment):
        raise HTTPException(
            status_code=403,
            detail=(
                f"You can only decommission your own team's development resources. "
                f"This is a '{resource.environment}' resource belonging to team '{resource.team}'."
            ),
        )

    if resource.status in (ResourceStatus.DELETED, ResourceStatus.DECOMMISSIONING):
        raise HTTPException(status_code=409, detail=f"Resource is already in '{resource.status}' state")

    orchestrator = _get_orchestrator()
    result = await orchestrator.decommission(resource, actor=user_ctx.user)

    if not result.success:
        raise HTTPException(status_code=409, detail=result.error)

    return {"id": resource.id, "status": resource.status, "message": result.message}


@router.get(
    "/{resource_id}/compliance",
    response_model=ComplianceResponse,
    summary="Get compliance status",
)
async def get_compliance(
    resource_id: str,
    user_ctx: UserContext = Depends(get_current_user),
) -> ComplianceResponse:
    """Get compliance — team-scoped for users."""
    resource = _get_resource_or_404(resource_id)
    _enforce_team_access(user_ctx, resource)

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
)
async def get_resource_events(
    resource_id: str,
    user_ctx: UserContext = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=200),
) -> EventListResponse:
    """Get events — team-scoped for users."""
    resource = _get_resource_or_404(resource_id)
    _enforce_team_access(user_ctx, resource)

    event_bus = get_event_bus()
    events = event_bus.get_events(resource_id=resource_id, limit=limit)

    return EventListResponse(
        resource_id=resource_id,
        events=[
            EventResponse(id=e.id, type=e.type, timestamp=e.timestamp, actor=e.actor, payload=e.payload)
            for e in events
        ],
        total=len(events),
    )
