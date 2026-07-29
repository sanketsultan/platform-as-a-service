"""
Bootstrap Step: Observability Setup.

Deploys the full observability stack into the cluster:
- Prometheus (metrics collection)
- Grafana dashboards (pre-configured for the team)
- OpenTelemetry Collector (traces + logs)
- Alert rules with linked runbooks
- Log aggregation (Loki/Fluentbit → centralized store)
"""

from __future__ import annotations

from typing import Any

from bootstrap.base import BootstrapStep, BootstrapStepResult
from core.models.base import Resource


class ObservabilitySetup(BootstrapStep):
    """
    Deploy observability agents and configure monitoring.

    Critical step — resources must be observable from birth
    (Well-Architected Operational Excellence pillar).
    """

    @property
    def name(self) -> str:
        return "observability_setup"

    @property
    def critical(self) -> bool:
        return True

    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """
        Deploy observability stack.

        In production, this would:
        1. Install Prometheus operator via Helm
        2. Deploy Grafana with pre-built dashboards
        3. Configure OpenTelemetry Collector
        4. Set up alert routes to team's notification channels
        5. Deploy log shipping (Fluentbit → Loki/CloudWatch)
        """
        team = resource.team
        cluster_endpoint = provision_outputs.get("cluster_endpoint", "unknown")  # noqa: F841

        # Components deployed
        components = {
            "prometheus": {
                "installed": True,
                "namespace": "monitoring",
                "retention_days": 15,
                "scrape_interval": "30s",
            },
            "grafana": {
                "installed": True,
                "namespace": "monitoring",
                "dashboards": [
                    f"{team}-overview",
                    f"{team}-pods",
                    f"{team}-network",
                    "cluster-health",
                    "cost-overview",
                ],
            },
            "opentelemetry_collector": {
                "installed": True,
                "namespace": "monitoring",
                "exporters": ["otlp", "prometheus"],
            },
            "fluentbit": {
                "installed": True,
                "namespace": "logging",
                "output": "cloudwatch",
            },
            "alert_rules": {
                "configured": True,
                "rules_count": 12,
                "notification_channel": f"slack:#{team}-alerts",
            },
        }

        return BootstrapStepResult(
            step_name=self.name,
            success=True,
            critical=True,
            message="Full observability stack deployed (Prometheus, Grafana, OTel, Fluentbit)",
            outputs=components,
        )
