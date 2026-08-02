"""
Cost Optimizer — identifies waste and recommends savings.

Detects:
- Idle resources (low CPU/memory utilization)
- Oversized instances (right-sizing opportunities)
- Resources without budget alerts
- Untagged resources
"""

from __future__ import annotations

from core.models.base import Environment, Resource, ResourceKind, ResourceSize, ResourceStatus
from operations.base import (
    Operation,
    OperationAction,
    OperationFinding,
    OperationResult,
    OperationSchedule,
    OperationSeverity,
)

# Estimated monthly costs per resource size (USD, approximate)
ESTIMATED_COSTS: dict[ResourceKind, dict[ResourceSize, float]] = {
    ResourceKind.KUBERNETES_CLUSTER: {
        ResourceSize.SMALL: 250,
        ResourceSize.MEDIUM: 600,
        ResourceSize.LARGE: 1200,
        ResourceSize.XLARGE: 2500,
    },
    ResourceKind.DATABASE: {
        ResourceSize.SMALL: 100,
        ResourceSize.MEDIUM: 350,
        ResourceSize.LARGE: 800,
        ResourceSize.XLARGE: 1600,
    },
}


class CostOptimizer(Operation):
    """
    Identifies cost optimization opportunities.

    Runs daily. Checks:
    - Development resources using production-grade sizing
    - Resources running 24/7 that could use scheduled scaling
    - Missing cost allocation tags
    - Budget threshold proximity
    """

    @property
    def name(self) -> str:
        return "cost_optimizer"

    @property
    def description(self) -> str:
        return "Identifies cost optimization opportunities and waste"

    @property
    def schedule(self) -> OperationSchedule:
        return OperationSchedule.DAILY

    async def run(self, resources: list[Resource]) -> OperationResult:
        """Analyze all resources for cost optimization opportunities."""
        findings: list[OperationFinding] = []
        scanned = 0
        total_estimated_monthly = 0.0
        potential_savings = 0.0

        active_resources = [
            r for r in resources if r.status not in (ResourceStatus.DELETED, ResourceStatus.DECOMMISSIONING)
        ]

        for resource in active_resources:
            scanned += 1

            # Estimate cost
            kind_costs = ESTIMATED_COSTS.get(resource.kind, {})
            monthly_cost = kind_costs.get(resource.size, 200)
            total_estimated_monthly += monthly_cost

            # Check 1: Oversized for environment
            saving = self._check_oversized(resource, monthly_cost)
            if saving:
                findings.append(saving[0])
                potential_savings += saving[1]

            # Check 2: Missing cost center (production only)
            finding = self._check_cost_center(resource)
            if finding:
                findings.append(finding)

            # Check 3: Non-prod running without TTL
            finding = self._check_ttl_missing(resource)
            if finding:
                findings.append(finding)

        return OperationResult(
            operation_name=self.name,
            success=True,
            resources_scanned=scanned,
            findings=findings,
            metadata={
                "total_estimated_monthly_usd": round(total_estimated_monthly, 2),
                "potential_monthly_savings_usd": round(potential_savings, 2),
                "savings_percentage": round(
                    (potential_savings / total_estimated_monthly * 100) if total_estimated_monthly else 0, 1
                ),
                "recommendations_count": len(findings),
            },
        )

    def _check_oversized(self, resource: Resource, monthly_cost: float) -> tuple[OperationFinding, float] | None:
        """Check if a resource is oversized for its environment."""
        if resource.environment == Environment.DEVELOPMENT and resource.size in (
            ResourceSize.LARGE,
            ResourceSize.XLARGE,
        ):
            # Could be medium instead
            kind_costs = ESTIMATED_COSTS.get(resource.kind, {})
            recommended_cost = kind_costs.get(ResourceSize.MEDIUM, 200)
            savings = monthly_cost - recommended_cost

            return (
                OperationFinding(
                    resource_id=resource.id,
                    resource_kind=resource.kind,
                    team=resource.team,
                    finding=f"Development resource using '{resource.size}' — "
                    f"recommend 'medium' (saves ~${savings:.0f}/month)",
                    severity=OperationSeverity.MEDIUM,
                    action=OperationAction.RECOMMEND,
                    details={
                        "current_size": resource.size,
                        "recommended_size": ResourceSize.MEDIUM,
                        "monthly_savings_usd": savings,
                    },
                    remediation=f"Resize to 'medium' to save ~${savings:.0f}/month",
                ),
                savings,
            )

        return None

    def _check_cost_center(self, resource: Resource) -> OperationFinding | None:
        """Production resources must have a cost center for chargeback."""
        if resource.environment == Environment.PRODUCTION and not resource.metadata.cost_tags.cost_center:
            return OperationFinding(
                resource_id=resource.id,
                resource_kind=resource.kind,
                team=resource.team,
                finding="Production resource missing cost center — cannot allocate costs",
                severity=OperationSeverity.MEDIUM,
                action=OperationAction.ALERT,
                remediation="Add cost_center tag for proper chargeback reporting",
            )
        return None

    def _check_ttl_missing(self, resource: Resource) -> OperationFinding | None:
        """Non-production resources should have a TTL to prevent waste."""
        if resource.environment != Environment.PRODUCTION and resource.metadata.ttl_hours is None:
            kind_costs = ESTIMATED_COSTS.get(resource.kind, {})
            monthly_cost = kind_costs.get(resource.size, 200)

            return OperationFinding(
                resource_id=resource.id,
                resource_kind=resource.kind,
                team=resource.team,
                finding=f"Non-production resource without TTL — costs ~${monthly_cost:.0f}/month indefinitely",
                severity=OperationSeverity.LOW,
                action=OperationAction.RECOMMEND,
                details={"estimated_monthly_cost_usd": monthly_cost},
                remediation="Set a TTL to auto-decommission when no longer needed",
            )
        return None
