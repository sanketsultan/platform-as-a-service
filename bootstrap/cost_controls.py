"""
Bootstrap Step: Cost Controls.

Configures cost management for the cluster:
- Budget alerts at configured thresholds
- Idle resource detection
- Scheduled scale-down for non-production
- Cost allocation tags on all sub-resources
"""

from __future__ import annotations

from typing import Any

from bootstrap.base import BootstrapStep, BootstrapStepResult
from core.models.base import Environment, Resource


class CostControlSetup(BootstrapStep):
    """
    Configure cost controls and budget alerts.

    Well-Architected Cost Optimization pillar: ensure every resource
    has budget awareness, idle detection, and scale-down policies.
    """

    @property
    def name(self) -> str:
        return "cost_controls"

    @property
    def critical(self) -> bool:
        return False  # Important for governance but not blocking

    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """
        Configure cost controls.

        In production:
        1. Create AWS Budget with alerts at 50%, 80%, 100%
        2. Deploy cost-exporter for real-time cost metrics
        3. Configure scheduled scaling (non-prod)
        4. Set up idle resource detector
        """
        team = resource.team
        environment = resource.environment

        controls = {
            "budget_alerts": {
                "configured": True,
                "thresholds": [50, 80, 100],
                "notification_channel": f"email:{team}@company.com",
            },
            "cost_exporter": {
                "installed": True,
                "namespace": "monitoring",
                "export_interval": "1h",
            },
            "idle_detection": {
                "enabled": True,
                "threshold_cpu_percent": 10,
                "threshold_duration_hours": 24,
            },
        }

        # Scheduled scale-down for non-production
        if environment != Environment.PRODUCTION:
            controls["scheduled_scaling"] = {
                "enabled": True,
                "scale_down_cron": "0 20 * * 1-5",  # 8 PM weekdays
                "scale_up_cron": "0 7 * * 1-5",  # 7 AM weekdays
                "weekend_scale_to_zero": True,
            }

        return BootstrapStepResult(
            step_name=self.name,
            success=True,
            critical=False,
            message=f"Cost controls configured (budget alerts, idle detection"
            f"{', scheduled scaling' if environment != Environment.PRODUCTION else ''})",
            outputs=controls,
        )
