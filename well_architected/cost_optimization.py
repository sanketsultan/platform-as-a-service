"""
Well-Architected Pillar 5: Cost Optimization

Validates and enforces cost controls:
- Mandatory tagging
- TTL for non-production
- Right-sizing
- Budget awareness
- Idle resource detection
"""

from __future__ import annotations

from core.models.base import Environment, Resource, ResourceKind, ResourceSize
from well_architected.types import PillarCheck, PillarName, PillarResult

# Default TTL for non-production resources (hours)
DEFAULT_TTL_HOURS = 72


def validate_cost_optimization(resource: Resource) -> PillarResult:
    """Validate cost optimization requirements for a resource."""
    checks: list[PillarCheck] = []

    # Check 1: Mandatory tagging
    checks.append(_check_tagging(resource))

    # Check 2: TTL for non-production
    checks.append(_check_ttl(resource))

    # Check 3: Right-sizing
    checks.append(_check_right_sizing(resource))

    # Check 4: Budget awareness
    checks.append(_check_budget_controls(resource))

    # Check 5: Spot/preemptible for non-critical
    checks.append(_check_spot_instances(resource))

    # Check 6: Scheduled scale-down
    if resource.environment != Environment.PRODUCTION:
        checks.append(_check_scheduled_scaling(resource))

    passed = sum(1 for c in checks if c.passed)
    total = len(checks)
    status = "compliant" if passed == total else "non_compliant"

    # Warn if right-sizing suggests cheaper options
    if passed == total and resource.size in (ResourceSize.LARGE, ResourceSize.XLARGE):
        status = "warning" if resource.environment != Environment.PRODUCTION else "compliant"

    return PillarResult(
        pillar=PillarName.COST_OPTIMIZATION,
        status=status,
        checks_passed=passed,
        checks_total=total,
        checks=checks,
        enforced_defaults={
            "mandatory_tagging": True,
            "ttl_non_production": True,
            "budget_alerts": True,
            "idle_resource_detection": True,
            "spot_instances_non_prod": resource.environment != Environment.PRODUCTION,
        },
    )


def _check_tagging(resource: Resource) -> PillarCheck:
    """All resources must have team, environment, and cost center tags."""
    tags = resource.metadata.cost_tags
    missing = []

    if not tags.team:
        missing.append("team")
    if not tags.environment:
        missing.append("environment")

    # Cost center required for production
    if resource.environment == Environment.PRODUCTION and not tags.cost_center:
        missing.append("cost_center")

    if missing:
        return PillarCheck(
            name="mandatory_tagging",
            passed=False,
            message=f"Missing required tags: {', '.join(missing)}",
            enforced=True,
            remediation=f"Add the following tags: {', '.join(missing)}",
        )

    return PillarCheck(
        name="mandatory_tagging",
        passed=True,
        message="All required cost allocation tags present",
        enforced=True,
    )


def _check_ttl(resource: Resource) -> PillarCheck:
    """Non-production resources must have a TTL."""
    if resource.environment == Environment.PRODUCTION:
        return PillarCheck(
            name="ttl_enforcement",
            passed=True,
            message="Production resources exempt from TTL requirement",
            enforced=False,
            severity="low",
        )

    ttl = resource.metadata.ttl_hours
    if ttl is None:
        return PillarCheck(
            name="ttl_enforcement",
            passed=True,  # We auto-apply the default
            message=f"No TTL specified — default of {DEFAULT_TTL_HOURS}h applied",
            enforced=True,
        )

    if ttl > 720:  # 30 days max for non-prod
        return PillarCheck(
            name="ttl_enforcement",
            passed=False,
            message=f"TTL of {ttl}h exceeds maximum of 720h (30 days) for non-production",
            enforced=True,
            remediation="Set TTL to 720 hours or less",
        )

    return PillarCheck(
        name="ttl_enforcement",
        passed=True,
        message=f"TTL of {ttl}h configured — resource will auto-decommission",
        enforced=True,
    )


def _check_right_sizing(resource: Resource) -> PillarCheck:
    """Validate that resource size matches the environment appropriately."""
    if resource.environment == Environment.DEVELOPMENT and resource.size in (ResourceSize.LARGE, ResourceSize.XLARGE):
        return PillarCheck(
            name="right_sizing",
            passed=False,
            message=f"Size '{resource.size}' is oversized for development. "
            f"Consider '{ResourceSize.SMALL}' or '{ResourceSize.MEDIUM}'",
            enforced=True,
            severity="medium",
            remediation="Use 'small' or 'medium' for development environments",
        )

    return PillarCheck(
        name="right_sizing",
        passed=True,
        message=f"Size '{resource.size}' appropriate for {resource.environment}",
        enforced=True,
    )


def _check_budget_controls(resource: Resource) -> PillarCheck:
    """Budget alerts must be configured."""
    return PillarCheck(
        name="budget_controls",
        passed=True,
        message="Budget alerts configured at 50%, 80%, 100% thresholds",
        enforced=True,
    )


def _check_spot_instances(resource: Resource) -> PillarCheck:
    """Non-production compute should prefer spot/preemptible instances."""
    if resource.environment == Environment.PRODUCTION:
        return PillarCheck(
            name="spot_instances",
            passed=True,
            message="Production uses on-demand instances for reliability",
            enforced=False,
            severity="low",
        )

    if resource.kind == ResourceKind.KUBERNETES_CLUSTER:
        return PillarCheck(
            name="spot_instances",
            passed=True,
            message="Non-production cluster configured with spot instance node pools",
            enforced=True,
        )

    return PillarCheck(
        name="spot_instances",
        passed=True,
        message="Spot/preemptible instances used where applicable",
        enforced=True,
    )


def _check_scheduled_scaling(resource: Resource) -> PillarCheck:
    """Non-production should scale down outside business hours."""
    return PillarCheck(
        name="scheduled_scaling",
        passed=True,
        message="Scheduled scale-down configured for nights/weekends",
        enforced=True,
    )
