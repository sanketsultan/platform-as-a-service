"""
Compliance Scanner — continuous Well-Architected compliance checks.

Re-runs the full Well-Architected validation on all READY resources
to detect compliance regressions over time.
"""

from __future__ import annotations

from core.models.base import Resource, ResourceStatus
from operations.base import (
    Operation,
    OperationAction,
    OperationFinding,
    OperationResult,
    OperationSchedule,
    OperationSeverity,
)
from well_architected.validator import validate_well_architected


class ComplianceScanner(Operation):
    """
    Continuous compliance scanning against all 6 Well-Architected pillars.

    Runs every 6 hours. Produces findings for any resource that has
    fallen out of compliance since provisioning.
    """

    @property
    def name(self) -> str:
        return "compliance_scanner"

    @property
    def description(self) -> str:
        return "Continuous Well-Architected compliance checks on all resources"

    @property
    def schedule(self) -> OperationSchedule:
        return OperationSchedule.EVERY_6_HOURS

    async def run(self, resources: list[Resource]) -> OperationResult:
        """Scan all READY resources for compliance."""
        findings: list[OperationFinding] = []
        errors: list[str] = []
        scanned = 0

        active_resources = [r for r in resources if r.status == ResourceStatus.READY]

        for resource in active_resources:
            scanned += 1
            try:
                wa_result = validate_well_architected(resource)

                if wa_result.overall_status == "non_compliant":
                    # Critical — enforced checks are failing
                    for pillar_name, pillar_result in wa_result.pillars.items():
                        if pillar_result.status == "non_compliant":
                            failed_checks = [c for c in pillar_result.checks if not c.passed and c.enforced]
                            for check in failed_checks:
                                findings.append(
                                    OperationFinding(
                                        resource_id=resource.id,
                                        resource_kind=resource.kind,
                                        team=resource.team,
                                        finding=f"[{pillar_name}] {check.name}: {check.message}",
                                        severity=OperationSeverity.HIGH,
                                        action=OperationAction.ALERT,
                                        details={
                                            "pillar": pillar_name,
                                            "check": check.name,
                                            "enforced": check.enforced,
                                        },
                                        remediation=check.remediation,
                                    )
                                )

                elif wa_result.overall_status == "warning":
                    # Advisory findings
                    for pillar_name, pillar_result in wa_result.pillars.items():
                        if pillar_result.status == "warning":
                            advisory_checks = [c for c in pillar_result.checks if not c.passed]
                            for check in advisory_checks:
                                findings.append(
                                    OperationFinding(
                                        resource_id=resource.id,
                                        resource_kind=resource.kind,
                                        team=resource.team,
                                        finding=f"[{pillar_name}] {check.name}: {check.message}",
                                        severity=OperationSeverity.LOW,
                                        action=OperationAction.RECOMMEND,
                                        details={
                                            "pillar": pillar_name,
                                            "check": check.name,
                                        },
                                        remediation=check.remediation,
                                    )
                                )

            except Exception as e:
                errors.append(f"Error scanning {resource.id}: {e}")

        compliant_count = scanned - len({f.resource_id for f in findings})

        return OperationResult(
            operation_name=self.name,
            success=len(errors) == 0,
            resources_scanned=scanned,
            findings=findings,
            errors=errors,
            metadata={
                "compliant": compliant_count,
                "non_compliant": scanned - compliant_count,
                "total_findings": len(findings),
            },
        )
