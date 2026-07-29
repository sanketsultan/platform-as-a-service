"""
Unified Well-Architected Validator.

Orchestrates validation across all six pillars and produces a combined result.
This is the single entry point for the API layer to check Well-Architected compliance.

Every resource request passes through this validator before provisioning.
If any pillar fails with an enforced check, the request is rejected.
"""

from __future__ import annotations

from typing import Any

from core.models.base import Resource
from well_architected.cost_optimization import validate_cost_optimization
from well_architected.operational import validate_operational_excellence
from well_architected.performance import validate_performance
from well_architected.reliability import validate_reliability
from well_architected.security import validate_security
from well_architected.sustainability import validate_sustainability
from well_architected.types import PillarName, PillarResult, WellArchitectedResult


class WellArchitectedValidator:
    """
    Validates a resource request against all six Well-Architected pillars.

    This is Layer 2 in the architecture — runs after basic validation (Layer 1)
    and before the orchestrator / state machine (Layer 3).

    Each pillar validator returns a PillarResult with individual checks.
    The unified validator aggregates these into a WellArchitectedResult.
    """

    def validate(self, resource: Resource) -> WellArchitectedResult:
        """
        Run all pillar validations and return combined result.

        A resource is compliant only if ALL pillars pass.
        """
        pillar_results: dict[PillarName, PillarResult] = {}

        # Run each pillar validator
        pillar_results[PillarName.SECURITY] = validate_security(resource)
        pillar_results[PillarName.RELIABILITY] = validate_reliability(resource)
        pillar_results[PillarName.COST_OPTIMIZATION] = validate_cost_optimization(resource)
        pillar_results[PillarName.PERFORMANCE] = validate_performance(resource)
        pillar_results[PillarName.OPERATIONAL_EXCELLENCE] = validate_operational_excellence(resource)
        pillar_results[PillarName.SUSTAINABILITY] = validate_sustainability(resource)

        # Aggregate results
        total_passed = sum(r.checks_passed for r in pillar_results.values())
        total_checks = sum(r.checks_total for r in pillar_results.values())

        # Determine overall status
        non_compliant = [name for name, result in pillar_results.items() if result.status == "non_compliant"]
        warnings = [name for name, result in pillar_results.items() if result.status == "warning"]

        if non_compliant:
            overall_status = "non_compliant"
        elif warnings:
            overall_status = "warning"
        else:
            overall_status = "compliant"

        # Collect all enforced defaults
        enforced_defaults = self._collect_enforced_defaults(pillar_results)

        return WellArchitectedResult(
            overall_status=overall_status,
            pillars=pillar_results,
            total_checks_passed=total_passed,
            total_checks=total_checks,
            enforced_defaults=enforced_defaults,
        )

    def validate_pillar(self, resource: Resource, pillar: PillarName) -> PillarResult:
        """Validate a single pillar (useful for targeted re-checks)."""
        validators = {
            PillarName.SECURITY: validate_security,
            PillarName.RELIABILITY: validate_reliability,
            PillarName.COST_OPTIMIZATION: validate_cost_optimization,
            PillarName.PERFORMANCE: validate_performance,
            PillarName.OPERATIONAL_EXCELLENCE: validate_operational_excellence,
            PillarName.SUSTAINABILITY: validate_sustainability,
        }
        validator_fn = validators[pillar]
        return validator_fn(resource)

    def _collect_enforced_defaults(self, pillar_results: dict[PillarName, PillarResult]) -> dict[str, Any]:
        """Merge all enforced defaults from all pillars into a flat dict."""
        defaults: dict[str, Any] = {}
        for result in pillar_results.values():
            defaults.update(result.enforced_defaults)
        return defaults


# Module-level singleton
_validator = WellArchitectedValidator()


def validate_well_architected(resource: Resource) -> WellArchitectedResult:
    """Validate a resource against all Well-Architected pillars."""
    return _validator.validate(resource)


def validate_single_pillar(resource: Resource, pillar: PillarName) -> PillarResult:
    """Validate a resource against a single pillar."""
    return _validator.validate_pillar(resource, pillar)
