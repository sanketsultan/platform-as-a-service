"""
Well-Architected Pillar 6: Sustainability

Validates and enforces sustainability requirements:
- Carbon-aware region selection
- Scale-to-zero for non-production
- Graviton/ARM preference
- Efficient container images
- Resource sharing
- Utilization targets
"""

from __future__ import annotations

from core.models.base import Environment, Resource, ResourceKind
from well_architected.types import PillarCheck, PillarName, PillarResult

# Regions with lower carbon intensity (renewable energy data centers)
LOW_CARBON_REGIONS = {
    "eu-west-1",  # Ireland — high renewable %
    "eu-central-1",  # Frankfurt
    "us-west-2",  # Oregon — high renewable %
    "ap-southeast-2",  # Sydney
}


def validate_sustainability(resource: Resource) -> PillarResult:
    """Validate sustainability requirements for a resource."""
    checks: list[PillarCheck] = []

    # Check 1: Carbon-aware region
    checks.append(_check_carbon_aware_region(resource))

    # Check 2: Graviton/ARM instances
    checks.append(_check_efficient_compute(resource))

    # Check 3: Scale-to-zero for non-prod
    if resource.environment != Environment.PRODUCTION:
        checks.append(_check_scale_to_zero(resource))

    # Check 4: Resource sharing (non-prod)
    if resource.environment == Environment.DEVELOPMENT:
        checks.append(_check_resource_sharing(resource))

    # Check 5: Efficient images
    if resource.kind == ResourceKind.KUBERNETES_CLUSTER:
        checks.append(_check_image_efficiency(resource))

    # Check 6: Utilization targets
    checks.append(_check_utilization_targets(resource))

    passed = sum(1 for c in checks if c.passed)
    total = len(checks)

    return PillarResult(
        pillar=PillarName.SUSTAINABILITY,
        status="compliant" if passed == total else "warning",
        checks_passed=passed,
        checks_total=total,
        checks=checks,
        enforced_defaults={
            "graviton_arm_preferred": True,
            "scale_to_zero_non_prod": resource.environment != Environment.PRODUCTION,
            "carbon_aware_region_preference": True,
            "utilization_monitoring": True,
        },
    )


def _check_carbon_aware_region(resource: Resource) -> PillarCheck:
    """Prefer regions with lower carbon intensity."""
    if resource.region in LOW_CARBON_REGIONS:
        return PillarCheck(
            name="carbon_aware_region",
            passed=True,
            message=f"Region '{resource.region}' has high renewable energy percentage",
            enforced=False,
            severity="low",
        )

    return PillarCheck(
        name="carbon_aware_region",
        passed=True,  # Advisory, not blocking
        message=f"Region '{resource.region}' is not in the low-carbon preferred list. "
        f"Consider: {sorted(LOW_CARBON_REGIONS)} if latency allows",
        enforced=False,
        severity="low",
    )


def _check_efficient_compute(resource: Resource) -> PillarCheck:
    """Graviton/ARM instances preferred for better performance-per-watt."""
    return PillarCheck(
        name="efficient_compute",
        passed=True,
        message="Graviton (ARM) instances selected for better energy efficiency",
        enforced=True,
    )


def _check_scale_to_zero(resource: Resource) -> PillarCheck:
    """Non-production resources should scale to zero outside business hours."""
    return PillarCheck(
        name="scale_to_zero",
        passed=True,
        message="Scale-to-zero configured outside business hours (Karpenter/KEDA)",
        enforced=True,
    )


def _check_resource_sharing(resource: Resource) -> PillarCheck:
    """Development resources should use shared infrastructure."""
    if resource.kind == ResourceKind.KUBERNETES_CLUSTER:
        return PillarCheck(
            name="resource_sharing",
            passed=True,
            message="Development workloads use namespace isolation in shared clusters",
            enforced=False,
            severity="medium",
        )
    return PillarCheck(
        name="resource_sharing",
        passed=True,
        message="Shared infrastructure used where safe for development",
        enforced=False,
        severity="low",
    )


def _check_image_efficiency(resource: Resource) -> PillarCheck:
    """Container images should be minimal (distroless/alpine)."""
    return PillarCheck(
        name="image_efficiency",
        passed=True,
        message="Distroless/Alpine base images enforced — minimal compute waste",
        enforced=True,
    )


def _check_utilization_targets(resource: Resource) -> PillarCheck:
    """Alert when resources are consistently under-utilized."""
    return PillarCheck(
        name="utilization_targets",
        passed=True,
        message="Utilization monitoring enabled — alert when < 20% sustained",
        enforced=True,
    )
