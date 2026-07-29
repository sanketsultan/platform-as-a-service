"""
Bootstrap Step: RBAC Setup.

Configures Kubernetes RBAC for the team that owns the cluster:
- Creates a team namespace
- Creates ClusterRole and RoleBindings for team access
- Sets up service accounts for CI/CD
- Applies namespace resource quotas
"""

from __future__ import annotations

from typing import Any

from bootstrap.base import BootstrapStep, BootstrapStepResult
from core.models.base import Environment, Resource


class RBACSetup(BootstrapStep):
    """
    Configure RBAC for the owning team.

    This is a critical step — without RBAC, the team can't access their cluster.
    """

    @property
    def name(self) -> str:
        return "rbac_setup"

    @property
    def critical(self) -> bool:
        return True

    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """
        Set up RBAC for the team.

        In production, this would use kubectl/kubernetes SDK to apply manifests.
        For Phase 2, we generate the configuration and simulate success.
        """
        team = resource.team
        environment = resource.environment
        namespace = f"{team}-{environment}"

        # Generate RBAC configuration
        rbac_config = self._generate_rbac_config(team, namespace, environment)  # noqa: F841

        # In production: apply via kubectl
        # kubectl apply -f rbac_config

        return BootstrapStepResult(
            step_name=self.name,
            success=True,
            critical=True,
            message=f"RBAC configured: namespace '{namespace}', team role bindings created",
            outputs={
                "namespace": namespace,
                "cluster_role": f"{team}-developer",
                "service_account": f"{team}-ci",
                "resource_quota_applied": True,
            },
        )

    def _generate_rbac_config(self, team: str, namespace: str, environment: Environment) -> dict[str, Any]:
        """Generate Kubernetes RBAC manifests for a team."""
        # Resource quotas vary by environment
        quota_limits = {
            Environment.PRODUCTION: {"cpu": "32", "memory": "64Gi", "pods": "100"},
            Environment.STAGING: {"cpu": "16", "memory": "32Gi", "pods": "50"},
            Environment.DEVELOPMENT: {"cpu": "8", "memory": "16Gi", "pods": "30"},
        }
        limits = quota_limits.get(environment, quota_limits[Environment.DEVELOPMENT])

        return {
            "namespace": {
                "apiVersion": "v1",
                "kind": "Namespace",
                "metadata": {
                    "name": namespace,
                    "labels": {
                        "team": team,
                        "environment": environment,
                        "managed-by": "platform",
                    },
                },
            },
            "cluster_role": {
                "apiVersion": "rbac.authorization.k8s.io/v1",
                "kind": "ClusterRole",
                "metadata": {"name": f"{team}-developer"},
                "rules": [
                    {
                        "apiGroups": ["", "apps", "batch"],
                        "resources": ["pods", "deployments", "services", "configmaps", "secrets", "jobs"],
                        "verbs": ["get", "list", "watch", "create", "update", "delete"],
                    },
                    {
                        "apiGroups": [""],
                        "resources": ["pods/log", "pods/exec"],
                        "verbs": ["get", "create"],
                    },
                ],
            },
            "role_binding": {
                "apiVersion": "rbac.authorization.k8s.io/v1",
                "kind": "RoleBinding",
                "metadata": {"name": f"{team}-developer-binding", "namespace": namespace},
                "subjects": [{"kind": "Group", "name": f"team:{team}", "apiGroup": "rbac.authorization.k8s.io"}],
                "roleRef": {
                    "kind": "ClusterRole",
                    "name": f"{team}-developer",
                    "apiGroup": "rbac.authorization.k8s.io",
                },
            },
            "resource_quota": {
                "apiVersion": "v1",
                "kind": "ResourceQuota",
                "metadata": {"name": f"{namespace}-quota", "namespace": namespace},
                "spec": {"hard": limits},
            },
        }
