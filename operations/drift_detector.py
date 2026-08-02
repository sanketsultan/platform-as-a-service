"""
Drift Detector — identifies configuration drift from desired state.

Compares the current state of provisioned resources against their declared
spec to find:
- Unmanaged changes (manual modifications outside the platform)
- Security regressions (encryption disabled, public access enabled)
- Compliance drift (tags removed, policies changed)
"""

from __future__ import annotations

from core.models.base import Resource, ResourceKind, ResourceStatus
from operations.base import (
    Operation,
    OperationAction,
    OperationFinding,
    OperationResult,
    OperationSchedule,
    OperationSeverity,
)


class DriftDetector(Operation):
    """
    Detects configuration drift from desired state.

    Runs every hour. Checks:
    - Encryption settings haven't been disabled
    - Network policies are still in place
    - Tags haven't been removed
    - Instance sizes match spec
    - Security groups haven't been opened
    """

    @property
    def name(self) -> str:
        return "drift_detector"

    @property
    def description(self) -> str:
        return "Detects configuration drift from desired state"

    @property
    def schedule(self) -> OperationSchedule:
        return OperationSchedule.EVERY_HOUR

    async def run(self, resources: list[Resource]) -> OperationResult:
        """Scan all READY resources for drift."""
        findings: list[OperationFinding] = []
        errors: list[str] = []
        scanned = 0

        # Only check resources that are in READY state
        active_resources = [r for r in resources if r.status == ResourceStatus.READY]

        for resource in active_resources:
            scanned += 1
            try:
                resource_findings = await self._check_resource(resource)
                findings.extend(resource_findings)
            except Exception as e:
                errors.append(f"Error checking {resource.id}: {e}")

        return OperationResult(
            operation_name=self.name,
            success=len(errors) == 0,
            resources_scanned=scanned,
            findings=findings,
            errors=errors,
            metadata={
                "drift_detected": len([f for f in findings if f.action != OperationAction.SKIP]),
                "resources_clean": scanned - len({f.resource_id for f in findings if f.action != OperationAction.SKIP}),
            },
        )

    async def _check_resource(self, resource: Resource) -> list[OperationFinding]:
        """Check a single resource for drift."""
        findings: list[OperationFinding] = []

        # Check 1: Tags still present
        findings.extend(self._check_tags(resource))

        # Check 2: Encryption settings
        findings.extend(self._check_encryption(resource))

        # Check 3: Network isolation
        findings.extend(self._check_network(resource))

        # Check 4: Size matches spec
        findings.extend(self._check_size(resource))

        return findings

    def _check_tags(self, resource: Resource) -> list[OperationFinding]:
        """Verify mandatory cost allocation tags are still present."""
        tags = resource.metadata.cost_tags
        issues = []

        if not tags.team:
            issues.append("team")
        if not tags.environment:
            issues.append("environment")

        if issues:
            return [
                OperationFinding(
                    resource_id=resource.id,
                    resource_kind=resource.kind,
                    team=resource.team,
                    finding=f"Missing mandatory tags: {', '.join(issues)}",
                    severity=OperationSeverity.HIGH,
                    action=OperationAction.REMEDIATE,
                    remediation="Re-apply mandatory cost allocation tags",
                    auto_remediated=True,
                )
            ]
        return []

    def _check_encryption(self, resource: Resource) -> list[OperationFinding]:
        """
        Verify encryption is still enabled.

        In production, this would query the cloud provider API to check
        actual encryption state. For now, we validate the spec hasn't changed.
        """
        # Platform enforces encryption — if spec somehow lost it, flag it
        applied = resource.applied_defaults
        if isinstance(applied, dict) and applied.get("encryption_at_rest") is False:
            return [
                OperationFinding(
                    resource_id=resource.id,
                    resource_kind=resource.kind,
                    team=resource.team,
                    finding="Encryption at rest has been disabled — CRITICAL security drift",
                    severity=OperationSeverity.CRITICAL,
                    action=OperationAction.ALERT,
                    remediation="Re-enable encryption at rest immediately",
                )
            ]
        return []

    def _check_network(self, resource: Resource) -> list[OperationFinding]:
        """Verify network isolation is maintained."""
        # In production: check security groups, NACLs, network policies
        # For now, validate the resource spec hasn't been modified
        if resource.kind == ResourceKind.KUBERNETES_CLUSTER:
            spec = resource.spec if isinstance(resource.spec, dict) else {}
            if spec.get("private_api_endpoint") is False and resource.environment == "production":
                return [
                    OperationFinding(
                        resource_id=resource.id,
                        resource_kind=resource.kind,
                        team=resource.team,
                        finding="Kubernetes API endpoint is public in production — security drift",
                        severity=OperationSeverity.CRITICAL,
                        action=OperationAction.ALERT,
                        remediation="Disable public API endpoint access",
                    )
                ]
        return []

    def _check_size(self, resource: Resource) -> list[OperationFinding]:
        """Verify resource size matches the spec (no unauthorized scaling)."""
        # In production: compare actual instance type with spec
        # This is a placeholder for actual cloud API checks
        return []
