"""Kubernetes Cluster resource model."""

from __future__ import annotations

from pydantic import BaseModel, Field

from core.models.base import Environment, Resource, ResourceKind, ResourceMetadata, ResourceSize


class ClusterSpec(BaseModel):
    """Kubernetes cluster specification."""

    kubernetes_version: str = "1.29"
    node_count: int = 3
    node_instance_type: str | None = None  # Auto-selected based on size
    max_nodes: int = 10
    min_nodes: int = 2
    addons: list[str] = Field(default_factory=lambda: ["ingress-nginx", "cert-manager", "external-dns"])
    private_api_endpoint: bool = True
    enable_network_policies: bool = True
    pod_security_standards: str = "restricted"  # restricted | baseline | privileged


class ClusterAppliedDefaults(BaseModel):
    """Defaults applied by the Well-Architected policy engine for clusters."""

    multi_az: bool = True
    encryption_at_rest: bool = True
    encryption_in_transit: bool = True
    private_api_endpoint: bool = True
    network_policies: str = "deny-all-default"
    observability: str = "full-stack"
    backup_enabled: bool = True
    auto_scaling: bool = True
    pod_security_standards: str = "restricted"
    audit_logging: bool = True
    cost_tags: list[str] = Field(default_factory=list)


class KubernetesCluster(Resource):
    """
    Kubernetes Cluster resource.

    Provisions an EKS/AKS/GKE cluster with Well-Architected defaults:
    - Multi-AZ spread
    - Private API endpoint
    - Network policies (deny-all default)
    - OIDC authentication
    - Cluster autoscaler + HPA
    - Full observability stack
    """

    kind: ResourceKind = ResourceKind.KUBERNETES_CLUSTER
    spec: ClusterSpec = Field(default_factory=ClusterSpec)  # type: ignore[assignment]
    applied_defaults: ClusterAppliedDefaults = Field(  # type: ignore[assignment]
        default_factory=ClusterAppliedDefaults
    )

    @classmethod
    def create(
        cls,
        team: str,
        environment: Environment,
        region: str,
        size: ResourceSize = ResourceSize.MEDIUM,
        metadata: ResourceMetadata | None = None,
        spec: ClusterSpec | None = None,
    ) -> KubernetesCluster:
        """Factory method to create a cluster with sensible defaults."""
        if metadata is None:
            metadata = ResourceMetadata(
                created_by="system",
                cost_tags={"team": team, "environment": environment, "managed_by": "platform"},  # type: ignore[arg-type]
            )

        cluster = cls(
            team=team,
            environment=environment,
            region=region,
            size=size,
            metadata=metadata,
            spec=spec or ClusterSpec(),
        )

        # Apply cost tags
        cluster.applied_defaults.cost_tags = [
            f"team:{team}",
            f"env:{environment}",
            "managed-by:platform",
        ]

        # Non-prod gets fewer nodes
        if environment != Environment.PRODUCTION:
            cluster.spec.node_count = 2
            cluster.spec.min_nodes = 1
            cluster.spec.max_nodes = 5

        return cluster
