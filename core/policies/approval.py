"""
Approval policies.

Determines whether a resource request can be auto-approved or requires
manual approval from a platform admin.

Auto-approval rules:
- Non-production resources within quota → auto-approve
- Production resources that meet all policy checks → auto-approve
- Requests exceeding quota or requiring policy overrides → manual approval
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from core.models.base import Environment, Resource, ResourceKind, ResourceSize


class ApprovalDecision(StrEnum):
    """Outcome of the approval evaluation."""

    AUTO_APPROVED = "auto_approved"
    REQUIRES_APPROVAL = "requires_approval"
    DENIED = "denied"


class ApprovalRule(BaseModel):
    """A single approval rule with its evaluation result."""

    rule_name: str
    passed: bool
    reason: str
    requires_manual_approval: bool = False


class ApprovalResult(BaseModel):
    """Full result of the approval evaluation."""

    decision: ApprovalDecision
    rules_evaluated: list[ApprovalRule] = Field(default_factory=list)
    approver_required: str | None = None  # Role/team that must approve
    reason: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


# --- Thresholds that trigger manual approval ---

# Resources above this size in production require manual review
MANUAL_APPROVAL_PRODUCTION_SIZE = ResourceSize.LARGE

# Resource kinds that always require manual approval in production
HIGH_RISK_PRODUCTION_KINDS = {
    ResourceKind.KUBERNETES_CLUSTER,
    ResourceKind.NETWORK,
}


class ApprovalPolicy:
    """
    Evaluates whether a resource request should be auto-approved,
    requires manual approval, or should be denied.

    Rules are evaluated in order. If any rule requires manual approval,
    the whole request requires approval. If any rule denies, the request is denied.
    """

    def evaluate(self, resource: Resource) -> ApprovalResult:
        """Evaluate all approval rules for a resource request."""
        rules: list[ApprovalRule] = []

        # Rule 1: Non-production small/medium resources are auto-approved
        rules.append(self._check_environment_and_size(resource))

        # Rule 2: Production high-risk resources need approval
        rules.append(self._check_high_risk_production(resource))

        # Rule 3: XLarge resources always need approval
        rules.append(self._check_xlarge_restriction(resource))

        # Rule 4: Check if team is in good standing (no overdue resources, budget OK)
        rules.append(self._check_team_standing(resource))

        # Determine overall decision
        if any(not r.passed and not r.requires_manual_approval for r in rules):
            # Hard denial
            denied_rules = [r for r in rules if not r.passed and not r.requires_manual_approval]
            return ApprovalResult(
                decision=ApprovalDecision.DENIED,
                rules_evaluated=rules,
                reason=denied_rules[0].reason if denied_rules else "Request denied by policy",
            )

        if any(r.requires_manual_approval for r in rules):
            # Needs human review
            return ApprovalResult(
                decision=ApprovalDecision.REQUIRES_APPROVAL,
                rules_evaluated=rules,
                approver_required="platform-admin",
                reason="Resource request requires manual approval",
            )

        # All rules passed — auto-approve
        return ApprovalResult(
            decision=ApprovalDecision.AUTO_APPROVED,
            rules_evaluated=rules,
            reason="All approval rules passed — auto-approved",
        )

    def _check_environment_and_size(self, resource: Resource) -> ApprovalRule:
        """Non-production small/medium resources are always auto-approved."""
        if resource.environment != Environment.PRODUCTION:
            return ApprovalRule(
                rule_name="environment_and_size",
                passed=True,
                reason="Non-production resources are auto-approved",
            )

        # Production + large size → needs approval
        size_order = [ResourceSize.SMALL, ResourceSize.MEDIUM, ResourceSize.LARGE, ResourceSize.XLARGE]
        if size_order.index(resource.size) >= size_order.index(MANUAL_APPROVAL_PRODUCTION_SIZE):
            return ApprovalRule(
                rule_name="environment_and_size",
                passed=True,
                reason=f"Production '{resource.size}' resource requires manual approval",
                requires_manual_approval=True,
            )

        return ApprovalRule(
            rule_name="environment_and_size",
            passed=True,
            reason="Production small/medium resource — auto-approved",
        )

    def _check_high_risk_production(self, resource: Resource) -> ApprovalRule:
        """High-risk resource types in production always need approval."""
        if resource.environment == Environment.PRODUCTION and resource.kind in HIGH_RISK_PRODUCTION_KINDS:
            return ApprovalRule(
                rule_name="high_risk_production",
                passed=True,
                reason=f"'{resource.kind}' in production requires manual approval",
                requires_manual_approval=True,
            )

        return ApprovalRule(
            rule_name="high_risk_production",
            passed=True,
            reason="Resource type does not require additional approval",
        )

    def _check_xlarge_restriction(self, resource: Resource) -> ApprovalRule:
        """XLarge resources always require manual approval regardless of environment."""
        if resource.size == ResourceSize.XLARGE:
            return ApprovalRule(
                rule_name="xlarge_restriction",
                passed=True,
                reason="XLarge resources always require manual approval",
                requires_manual_approval=True,
            )

        return ApprovalRule(
            rule_name="xlarge_restriction",
            passed=True,
            reason="Resource size does not require additional approval",
        )

    def _check_team_standing(self, resource: Resource) -> ApprovalRule:
        """
        Check if the team is in good standing.

        In production, this would query:
        - Overdue TTL resources not cleaned up
        - Budget overages
        - Compliance violations
        """
        # For now, all teams are in good standing
        # This will be backed by a database lookup in the real implementation
        return ApprovalRule(
            rule_name="team_standing",
            passed=True,
            reason=f"Team '{resource.team}' is in good standing",
        )


# Module-level convenience function
_default_policy = ApprovalPolicy()


def evaluate_approval(resource: Resource) -> ApprovalResult:
    """Evaluate approval using the default policy."""
    return _default_policy.evaluate(resource)
