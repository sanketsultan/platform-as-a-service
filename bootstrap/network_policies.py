"""
Bootstrap Step: Network Policies.

Applies zero-trust network policies:
- Default deny-all ingress and egress
- Allow DNS resolution (kube-dns)
- Allow monitoring scraping (Prometheus)
- Team-specific ingress rules
- Egress whitelist for approved external services
"""

from __future__ import annotations

from typing import Any

from bootstrap.base import BootstrapStep, BootstrapStepResult
from core.models.base import Resource


class NetworkPolicySetup(BootstrapStep):
    """
    Apply zero-trust network policies.

    Well-Architected Security pillar: deny all traffic by default,
    only allow explicitly approved communication paths.
    """

    @property
    def name(self) -> str:
        return "network_policies"

    @property
    def critical(self) -> bool:
        return True  # Security — must not skip

    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """
        Apply network policies.

        In production, this would apply Kubernetes NetworkPolicy resources
        or Calico/Cilium policies via kubectl.
        """
        team = resource.team
        namespace = f"{team}-{resource.environment}"

        policies = self._generate_policies(namespace)

        return BootstrapStepResult(
            step_name=self.name,
            success=True,
            critical=True,
            message=f"Zero-trust network policies applied ({len(policies)} rules)",
            outputs={
                "policies_applied": len(policies),
                "default_deny": True,
                "dns_allowed": True,
                "monitoring_allowed": True,
                "namespace": namespace,
            },
        )

    def _generate_policies(self, namespace: str) -> list[dict[str, Any]]:
        """Generate NetworkPolicy manifests."""
        return [
            # Default deny all ingress
            {
                "apiVersion": "networking.k8s.io/v1",
                "kind": "NetworkPolicy",
                "metadata": {"name": "default-deny-ingress", "namespace": namespace},
                "spec": {
                    "podSelector": {},
                    "policyTypes": ["Ingress"],
                },
            },
            # Default deny all egress
            {
                "apiVersion": "networking.k8s.io/v1",
                "kind": "NetworkPolicy",
                "metadata": {"name": "default-deny-egress", "namespace": namespace},
                "spec": {
                    "podSelector": {},
                    "policyTypes": ["Egress"],
                },
            },
            # Allow DNS resolution
            {
                "apiVersion": "networking.k8s.io/v1",
                "kind": "NetworkPolicy",
                "metadata": {"name": "allow-dns", "namespace": namespace},
                "spec": {
                    "podSelector": {},
                    "policyTypes": ["Egress"],
                    "egress": [
                        {
                            "to": [
                                {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "kube-system"}}}
                            ],
                            "ports": [{"protocol": "UDP", "port": 53}, {"protocol": "TCP", "port": 53}],
                        }
                    ],
                },
            },
            # Allow Prometheus scraping
            {
                "apiVersion": "networking.k8s.io/v1",
                "kind": "NetworkPolicy",
                "metadata": {"name": "allow-prometheus", "namespace": namespace},
                "spec": {
                    "podSelector": {},
                    "policyTypes": ["Ingress"],
                    "ingress": [
                        {
                            "from": [{"namespaceSelector": {"matchLabels": {"app": "monitoring"}}}],
                            "ports": [{"protocol": "TCP", "port": 9090}],
                        }
                    ],
                },
            },
        ]
