"""Network resource model — VPCs, subnets, DNS zones, load balancers."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from core.models.base import Environment, Resource, ResourceKind, ResourceMetadata, ResourceSize


class NetworkType(StrEnum):
    """Types of network resources."""

    VPC = "vpc"
    SUBNET = "subnet"
    DNS_ZONE = "dns_zone"
    LOAD_BALANCER = "load_balancer"


class NetworkSpec(BaseModel):
    """Network specification."""

    network_type: NetworkType = NetworkType.VPC
    cidr_block: str = "10.0.0.0/16"
    availability_zones: int = 3
    private_subnets: int = 3
    public_subnets: int = 3
    enable_nat_gateway: bool = True
    single_nat_gateway: bool = False  # One per AZ for production
    enable_vpn_gateway: bool = False
    enable_flow_logs: bool = True
    enable_dns_hostnames: bool = True
    enable_dns_support: bool = True
    vpc_endpoints: list[str] = Field(default_factory=lambda: ["s3", "dynamodb", "ecr.api", "ecr.dkr", "sts", "logs"])


class NetworkAppliedDefaults(BaseModel):
    """Defaults applied by the Well-Architected policy engine for networks."""

    private_subnets_only_for_workloads: bool = True
    flow_logs_enabled: bool = True
    nacls_configured: bool = True
    vpc_endpoints_enabled: bool = True
    dns_resolution_enabled: bool = True
    nat_gateway_ha: bool = True
    security_groups_least_privilege: bool = True
    no_public_ingress_by_default: bool = True
    cost_tags: list[str] = Field(default_factory=list)


class Network(Resource):
    """
    Network resource.

    Provisions VPCs, subnets, and networking with Well-Architected defaults:
    - Private subnets for all workloads
    - Flow logs enabled
    - VPC endpoints for AWS services (no internet traversal)
    - NAT gateways in each AZ for HA
    - Least-privilege security groups
    """

    kind: ResourceKind = ResourceKind.NETWORK
    spec: NetworkSpec = Field(default_factory=NetworkSpec)  # type: ignore[assignment]
    applied_defaults: NetworkAppliedDefaults = Field(  # type: ignore[assignment]
        default_factory=NetworkAppliedDefaults
    )

    @classmethod
    def create(
        cls,
        team: str,
        environment: Environment,
        region: str,
        size: ResourceSize = ResourceSize.MEDIUM,
        metadata: ResourceMetadata | None = None,
        spec: NetworkSpec | None = None,
    ) -> Network:
        """Factory method to create a network with sensible defaults."""
        if metadata is None:
            metadata = ResourceMetadata(
                created_by="system",
                cost_tags={"team": team, "environment": environment, "managed_by": "platform"},  # type: ignore[arg-type]
            )

        network = cls(
            team=team,
            environment=environment,
            region=region,
            size=size,
            metadata=metadata,
            spec=spec or NetworkSpec(),
        )

        # Apply cost tags
        network.applied_defaults.cost_tags = [
            f"team:{team}",
            f"env:{environment}",
            "managed-by:platform",
        ]

        # Non-prod can use single NAT gateway to save costs
        if environment != Environment.PRODUCTION:
            network.spec.single_nat_gateway = True
            network.applied_defaults.nat_gateway_ha = False
            network.spec.availability_zones = 2
            network.spec.private_subnets = 2
            network.spec.public_subnets = 2

        return network
