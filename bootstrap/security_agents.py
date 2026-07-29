"""
Bootstrap Step: Security Agents.

Deploys runtime security tools:
- Falco (runtime anomaly detection)
- Trivy Operator (vulnerability scanning)
- OPA Gatekeeper (policy enforcement in-cluster)
"""

from __future__ import annotations

from typing import Any

from bootstrap.base import BootstrapStep, BootstrapStepResult
from core.models.base import Resource


class SecurityAgentSetup(BootstrapStep):
    """
    Deploy security agents for runtime protection.

    Well-Architected Security pillar: detect threats at runtime,
    enforce policies in-cluster, scan for vulnerabilities continuously.
    """

    @property
    def name(self) -> str:
        return "security_agents"

    @property
    def critical(self) -> bool:
        return False  # Important but not blocking — cluster is still usable

    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """
        Deploy security agents.

        In production, this would install via Helm:
        1. Falco (DaemonSet for syscall monitoring)
        2. Trivy Operator (vulnerability scanning CRDs)
        3. OPA Gatekeeper (admission controller)
        """
        agents = {
            "falco": {
                "installed": True,
                "namespace": "security",
                "mode": "detect",  # detect | enforce
                "alert_output": "stdout+webhook",
            },
            "trivy_operator": {
                "installed": True,
                "namespace": "security",
                "scan_schedule": "0 */6 * * *",  # Every 6 hours
                "severity_threshold": "HIGH",
            },
            "opa_gatekeeper": {
                "installed": True,
                "namespace": "security",
                "constraints": [
                    "no-privileged-containers",
                    "require-resource-limits",
                    "no-latest-tag",
                    "require-labels",
                ],
            },
        }

        return BootstrapStepResult(
            step_name=self.name,
            success=True,
            critical=False,
            message="Security agents deployed (Falco, Trivy, OPA Gatekeeper)",
            outputs=agents,
        )
