"""
Quota enforcement policies.

Controls how many and what size resources a team can provision.
Prevents runaway costs and ensures fair resource distribution.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from core.models.base import Environment, Resource, ResourceKind, ResourceSize


class TeamQuota(BaseModel):
    """Quota limits for a team."""

    # Max resources per kind
    max_clusters: int = 5
    max_databases: int = 10
    max_networks: int = 3
    max_storage: int = 20

    # Max resources per environment
    max_production_resources: int = 20
    max_staging_resources: int = 30
    max_development_resources: int = 50

    # Size restrictions
    max_size_development: ResourceSize = ResourceSize.MEDIUM
    max_size_staging: ResourceSize = ResourceSize.LARGE

    # Budget (monthly, USD)
    monthly_budget_usd: float = 10000.0
    current_spend_usd: float = 0.0


class QuotaResult(BaseModel):
    """Result of a quota check."""

    allowed: bool
    reason: str | None = None
    current_usage: dict[str, Any] = Field(default_factory=dict)
    limit: dict[str, Any] = Field(default_factory=dict)
    remaining: dict[str, Any] = Field(default_factory=dict)


# Default quotas per team — in production, this would come from a database
_DEFAULT_QUOTA = TeamQuota()


class QuotaPolicy:
    """
    Evaluates whether a resource request is within the team's quota.

    In production, quotas are stored per-team in the database and can be
    adjusted by platform admins. This implementation uses static defaults.
    """

    def __init__(self, team_quotas: dict[str, TeamQuota] | None = None):
        self._quotas = team_quotas or {}

    def get_quota(self, team: str) -> TeamQuota:
        """Get quota for a team (falls back to defaults)."""
        return self._quotas.get(team, _DEFAULT_QUOTA)

    def check(
        self,
        resource: Resource,
        existing_resources: list[Resource] | None = None,
    ) -> QuotaResult:
        """
        Check if a resource request is within quota.

        Args:
            resource: The requested resource.
            existing_resources: Currently active resources for the team.
        """
        quota = self.get_quota(resource.team)
        existing = existing_resources or []

        # Check resource kind limits
        kind_count = sum(1 for r in existing if r.kind == resource.kind)
        kind_limit = self._get_kind_limit(quota, resource.kind)

        if kind_count >= kind_limit:
            return QuotaResult(
                allowed=False,
                reason=f"Team '{resource.team}' has reached the maximum of {kind_limit} {resource.kind} resources",
                current_usage={"kind_count": kind_count},
                limit={"kind_limit": kind_limit},
            )

        # Check environment limits
        env_count = sum(1 for r in existing if r.environment == resource.environment)
        env_limit = self._get_env_limit(quota, resource.environment)

        if env_count >= env_limit:
            return QuotaResult(
                allowed=False,
                reason=f"Team '{resource.team}' has reached the maximum of "
                f"{env_limit} resources in {resource.environment}",
                current_usage={"env_count": env_count},
                limit={"env_limit": env_limit},
            )

        # Check size restrictions for non-production
        size_check = self._check_size_restriction(quota, resource)
        if not size_check.allowed:
            return size_check

        # Check budget
        if quota.current_spend_usd >= quota.monthly_budget_usd:
            return QuotaResult(
                allowed=False,
                reason=f"Team '{resource.team}' has exceeded monthly budget "
                f"(${quota.current_spend_usd:.2f} / ${quota.monthly_budget_usd:.2f})",
                current_usage={"spend_usd": quota.current_spend_usd},
                limit={"budget_usd": quota.monthly_budget_usd},
            )

        return QuotaResult(
            allowed=True,
            current_usage={
                "kind_count": kind_count,
                "env_count": env_count,
                "spend_usd": quota.current_spend_usd,
            },
            limit={
                "kind_limit": kind_limit,
                "env_limit": env_limit,
                "budget_usd": quota.monthly_budget_usd,
            },
            remaining={
                "kind_remaining": kind_limit - kind_count,
                "env_remaining": env_limit - env_count,
                "budget_remaining_usd": quota.monthly_budget_usd - quota.current_spend_usd,
            },
        )

    def _get_kind_limit(self, quota: TeamQuota, kind: ResourceKind) -> int:
        """Get the resource limit for a specific kind."""
        limits = {
            ResourceKind.KUBERNETES_CLUSTER: quota.max_clusters,
            ResourceKind.DATABASE: quota.max_databases,
            ResourceKind.NETWORK: quota.max_networks,
            ResourceKind.STORAGE: quota.max_storage,
        }
        return limits.get(kind, 10)  # Default to 10 for unlisted kinds

    def _get_env_limit(self, quota: TeamQuota, environment: Environment) -> int:
        """Get the resource limit for an environment."""
        limits = {
            Environment.PRODUCTION: quota.max_production_resources,
            Environment.STAGING: quota.max_staging_resources,
            Environment.DEVELOPMENT: quota.max_development_resources,
        }
        return limits.get(environment, 50)

    def _check_size_restriction(self, quota: TeamQuota, resource: Resource) -> QuotaResult:
        """Check if the requested size is allowed for the environment."""
        size_order = [ResourceSize.SMALL, ResourceSize.MEDIUM, ResourceSize.LARGE, ResourceSize.XLARGE]

        if resource.environment == Environment.DEVELOPMENT:
            max_allowed = quota.max_size_development
            if size_order.index(resource.size) > size_order.index(max_allowed):
                return QuotaResult(
                    allowed=False,
                    reason=f"Maximum size for development is '{max_allowed}'. Requested: '{resource.size}'",
                )

        if resource.environment == Environment.STAGING:
            max_allowed = quota.max_size_staging
            if size_order.index(resource.size) > size_order.index(max_allowed):
                return QuotaResult(
                    allowed=False,
                    reason=f"Maximum size for staging is '{max_allowed}'. Requested: '{resource.size}'",
                )

        return QuotaResult(allowed=True)


# Module-level convenience function
_default_policy = QuotaPolicy()


def check_quota(
    resource: Resource,
    existing_resources: list[Resource] | None = None,
) -> QuotaResult:
    """Check quota using the default policy."""
    return _default_policy.check(resource, existing_resources)
