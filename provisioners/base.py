"""
Provisioner protocol — the interface all provisioning backends must implement.

This is the boundary between the platform orchestrator and the infrastructure
backends (Terraform, Crossplane, Helm, cloud APIs). The orchestrator only
interacts with provisioners through this interface.

Provisioners are:
- Pluggable: swap Terraform for Crossplane without changing the orchestrator
- Idempotent: every operation can be safely retried
- Async: provisioning takes minutes, not milliseconds
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from core.models.base import Resource, ResourceKind


class ProvisionerType(StrEnum):
    """Available provisioner backends."""

    TERRAFORM = "terraform"
    CROSSPLANE = "crossplane"
    HELM = "helm"
    CLOUD_API = "cloud_api"  # Direct cloud SDK calls
    MOCK = "mock"  # For testing


class ProvisionAction(StrEnum):
    """Actions a provisioner can perform."""

    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    VALIDATE = "validate"  # Dry-run / plan


@dataclass
class ProvisionResult:
    """Result of a provisioning operation."""

    success: bool
    action: ProvisionAction
    resource_id: str
    provisioner_type: ProvisionerType
    outputs: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    duration_seconds: float = 0.0
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))

    # Provider-specific identifiers (e.g., ARN, resource ID in cloud)
    provider_resource_id: str | None = None
    provider_metadata: dict[str, Any] = field(default_factory=dict)


class Provisioner(ABC):
    """
    Abstract base class for infrastructure provisioners.

    All provisioners must implement these methods. The orchestrator calls
    them in sequence during the resource lifecycle:

    1. validate() — dry-run to check if provisioning will succeed
    2. provision() — create the actual infrastructure
    3. update() — modify existing infrastructure
    4. destroy() — tear down infrastructure
    5. get_status() — check current state of provisioned resource
    """

    @property
    @abstractmethod
    def provisioner_type(self) -> ProvisionerType:
        """The type of this provisioner."""
        ...

    @property
    @abstractmethod
    def supported_kinds(self) -> set[ResourceKind]:
        """Resource kinds this provisioner can handle."""
        ...

    def supports(self, kind: ResourceKind) -> bool:
        """Check if this provisioner supports a resource kind."""
        return kind in self.supported_kinds

    @abstractmethod
    async def validate(self, resource: Resource) -> ProvisionResult:
        """
        Dry-run validation — check if provisioning will succeed.

        This should:
        - Verify credentials and permissions
        - Check resource quotas in the cloud provider
        - Run a plan/dry-run (e.g., terraform plan)
        - NOT create any actual infrastructure

        Returns a ProvisionResult with success=True if the plan is valid.
        """
        ...

    @abstractmethod
    async def provision(self, resource: Resource) -> ProvisionResult:
        """
        Create the infrastructure for a resource.

        Must be idempotent — if called twice with the same resource,
        the second call should detect the existing resource and return success.

        Returns a ProvisionResult with outputs (e.g., endpoint, ARN, IP).
        """
        ...

    @abstractmethod
    async def update(self, resource: Resource, changes: dict[str, Any]) -> ProvisionResult:
        """
        Update existing infrastructure to match new resource spec.

        Only applies the delta between current state and desired state.
        """
        ...

    @abstractmethod
    async def destroy(self, resource: Resource) -> ProvisionResult:
        """
        Tear down all infrastructure for a resource.

        Must be idempotent — if the resource doesn't exist, return success.
        Should clean up all associated resources (IAM roles, security groups, etc.).
        """
        ...

    @abstractmethod
    async def get_status(self, resource: Resource) -> dict[str, Any]:
        """
        Get the current status of provisioned infrastructure.

        Returns provider-specific status information.
        """
        ...


class MockProvisioner(Provisioner):
    """
    Mock provisioner for testing and local development.

    Simulates provisioning without creating real infrastructure.
    Useful for testing the orchestration layer.
    """

    @property
    def provisioner_type(self) -> ProvisionerType:
        return ProvisionerType.MOCK

    @property
    def supported_kinds(self) -> set[ResourceKind]:
        return set(ResourceKind)  # Supports all kinds

    async def validate(self, resource: Resource) -> ProvisionResult:
        """Mock validation — always succeeds."""
        return ProvisionResult(
            success=True,
            action=ProvisionAction.VALIDATE,
            resource_id=resource.id,
            provisioner_type=self.provisioner_type,
            outputs={"plan": "No changes needed (mock)"},
            duration_seconds=0.1,
        )

    async def provision(self, resource: Resource) -> ProvisionResult:
        """Mock provisioning — returns fake outputs."""
        outputs = self._generate_mock_outputs(resource)
        return ProvisionResult(
            success=True,
            action=ProvisionAction.CREATE,
            resource_id=resource.id,
            provisioner_type=self.provisioner_type,
            outputs=outputs,
            provider_resource_id=f"mock-{resource.kind}-{resource.id}",
            provider_metadata={"mock": True, "region": resource.region},
            duration_seconds=0.5,
        )

    async def update(self, resource: Resource, changes: dict[str, Any]) -> ProvisionResult:
        """Mock update — always succeeds."""
        return ProvisionResult(
            success=True,
            action=ProvisionAction.UPDATE,
            resource_id=resource.id,
            provisioner_type=self.provisioner_type,
            outputs={"changes_applied": list(changes.keys())},
            duration_seconds=0.3,
        )

    async def destroy(self, resource: Resource) -> ProvisionResult:
        """Mock destroy — always succeeds."""
        return ProvisionResult(
            success=True,
            action=ProvisionAction.DELETE,
            resource_id=resource.id,
            provisioner_type=self.provisioner_type,
            outputs={"destroyed": True},
            duration_seconds=0.2,
        )

    async def get_status(self, resource: Resource) -> dict[str, Any]:
        """Mock status — returns healthy."""
        return {
            "status": "running",
            "healthy": True,
            "provider_resource_id": f"mock-{resource.kind}-{resource.id}",
        }

    def _generate_mock_outputs(self, resource: Resource) -> dict[str, Any]:
        """Generate realistic-looking mock outputs based on resource kind."""
        if resource.kind == ResourceKind.KUBERNETES_CLUSTER:
            return {
                "cluster_endpoint": f"https://mock-eks-{resource.id}.{resource.region}.eks.amazonaws.com",
                "cluster_arn": f"arn:aws:eks:{resource.region}:123456789012:cluster/{resource.id}",
                "oidc_issuer": f"https://oidc.eks.{resource.region}.amazonaws.com/id/MOCK123",
                "security_group_id": "sg-mock12345",
                "node_group_arn": f"arn:aws:eks:{resource.region}:123456789012:nodegroup/{resource.id}/default",
            }
        if resource.kind == ResourceKind.DATABASE:
            return {
                "endpoint": f"mock-rds-{resource.id}.{resource.region}.rds.amazonaws.com",
                "port": 5432,
                "arn": f"arn:aws:rds:{resource.region}:123456789012:db:{resource.id}",
                "secret_arn": f"arn:aws:secretsmanager:{resource.region}:123456789012:secret:{resource.id}-creds",
            }
        if resource.kind == ResourceKind.NETWORK:
            return {
                "vpc_id": f"vpc-mock{resource.id[:8]}",
                "private_subnet_ids": ["subnet-priv1", "subnet-priv2", "subnet-priv3"],
                "public_subnet_ids": ["subnet-pub1", "subnet-pub2", "subnet-pub3"],
                "nat_gateway_ids": ["nat-mock1", "nat-mock2", "nat-mock3"],
            }
        if resource.kind == ResourceKind.STORAGE:
            return {
                "bucket_name": f"platform-{resource.team}-{resource.id}",
                "bucket_arn": f"arn:aws:s3:::platform-{resource.team}-{resource.id}",
                "kms_key_arn": f"arn:aws:kms:{resource.region}:123456789012:key/mock-key-id",
            }
        return {"resource_id": resource.id, "status": "provisioned"}


# --- Provisioner Registry ---


class ProvisionerRegistry:
    """
    Registry for provisioner backends.

    Maps resource kinds to their provisioner implementations.
    Allows multiple provisioners per kind (e.g., Terraform for prod,
    Mock for dev).
    """

    def __init__(self) -> None:
        self._provisioners: dict[ProvisionerType, Provisioner] = {}
        self._kind_mapping: dict[ResourceKind, ProvisionerType] = {}

    def register(self, provisioner: Provisioner) -> None:
        """Register a provisioner backend."""
        self._provisioners[provisioner.provisioner_type] = provisioner

    def set_kind_provisioner(self, kind: ResourceKind, provisioner_type: ProvisionerType) -> None:
        """Map a resource kind to a specific provisioner type."""
        if provisioner_type not in self._provisioners:
            raise ValueError(f"Provisioner '{provisioner_type}' not registered")
        self._kind_mapping[kind] = provisioner_type

    def get_provisioner(self, kind: ResourceKind) -> Provisioner:
        """Get the provisioner for a resource kind."""
        ptype = self._kind_mapping.get(kind)
        if ptype is None:
            # Fall back to mock if no specific mapping
            if ProvisionerType.MOCK in self._provisioners:
                return self._provisioners[ProvisionerType.MOCK]
            raise ValueError(f"No provisioner registered for '{kind}'")
        return self._provisioners[ptype]

    def get_by_type(self, provisioner_type: ProvisionerType) -> Provisioner:
        """Get a provisioner by its type."""
        if provisioner_type not in self._provisioners:
            raise ValueError(f"Provisioner '{provisioner_type}' not registered")
        return self._provisioners[provisioner_type]


def create_default_registry() -> ProvisionerRegistry:
    """Create a registry with the mock provisioner for development."""
    registry = ProvisionerRegistry()
    registry.register(MockProvisioner())

    # Map all kinds to mock for local development
    for kind in ResourceKind:
        registry.set_kind_provisioner(kind, ProvisionerType.MOCK)

    return registry
