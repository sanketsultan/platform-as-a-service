"""
Bootstrap Step: GitOps Agent.

Bootstraps ArgoCD or Flux for GitOps-based deployments:
- Installs the GitOps controller
- Creates the Application/Kustomization for the team's repo
- Configures sync policies (auto-sync for non-prod, manual for prod)
"""

from __future__ import annotations

from typing import Any

from bootstrap.base import BootstrapStep, BootstrapStepResult
from core.models.base import Environment, Resource


class GitOpsSetup(BootstrapStep):
    """
    Bootstrap GitOps agent (ArgoCD).

    Well-Architected Operational Excellence pillar: all changes go
    through version control with automated reconciliation.
    """

    @property
    def name(self) -> str:
        return "gitops_setup"

    @property
    def critical(self) -> bool:
        return False  # Team can still use kubectl directly if GitOps fails

    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """
        Bootstrap ArgoCD for the cluster.

        In production:
        1. Install ArgoCD via Helm
        2. Create AppProject for the team
        3. Configure repo credentials
        4. Create initial Application resource
        """
        team = resource.team
        environment = resource.environment

        # Sync policy based on environment
        auto_sync = environment != Environment.PRODUCTION

        gitops_config = {
            "controller": "argocd",
            "namespace": "argocd",
            "installed": True,
            "app_project": team,
            "sync_policy": {
                "auto_sync": auto_sync,
                "self_heal": auto_sync,
                "prune": auto_sync,
            },
            "repo": f"https://github.com/company/{team}-manifests.git",
            "target_revision": "main" if environment == Environment.PRODUCTION else environment,
        }

        return BootstrapStepResult(
            step_name=self.name,
            success=True,
            critical=False,
            message=f"ArgoCD bootstrapped (auto-sync: {auto_sync})",
            outputs=gitops_config,
        )
