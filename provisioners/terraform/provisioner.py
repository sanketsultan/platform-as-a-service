"""
Terraform Provisioner — implements the Provisioner interface.

Maps platform resource models to Terraform module variables,
delegates execution to the TerraformRunner, and translates
results back into platform-standard ProvisionResult objects.

Supports:
- KubernetesCluster → eks-cluster module
- Database → rds-instance module (future)
- Network → vpc-network module (future)
- Storage → s3-bucket module (future)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import structlog

from core.models.base import Environment, Resource, ResourceKind, ResourceSize
from provisioners.base import (
    ProvisionAction,
    Provisioner,
    ProvisionerType,
    ProvisionResult,
)
from provisioners.terraform.runner import TerraformRunner

logger = structlog.get_logger(__name__)

# Instance type mapping: size → Graviton instance types
INSTANCE_TYPES: dict[ResourceKind, dict[ResourceSize, list[str]]] = {
    ResourceKind.KUBERNETES_CLUSTER: {
        ResourceSize.SMALL: ["t4g.medium"],
        ResourceSize.MEDIUM: ["m6g.large"],
        ResourceSize.LARGE: ["m6g.xlarge"],
        ResourceSize.XLARGE: ["m6g.2xlarge"],
    },
}

# RDS instance class mapping: size → Graviton DB instance class
RDS_INSTANCE_CLASSES: dict[ResourceSize, str] = {
    ResourceSize.SMALL: "db.t4g.medium",
    ResourceSize.MEDIUM: "db.r6g.large",
    ResourceSize.LARGE: "db.r6g.xlarge",
    ResourceSize.XLARGE: "db.r6g.2xlarge",
}

# RDS storage defaults per size (GB)
RDS_STORAGE: dict[ResourceSize, dict[str, int]] = {
    ResourceSize.SMALL: {"allocated": 50, "max": 200},
    ResourceSize.MEDIUM: {"allocated": 100, "max": 500},
    ResourceSize.LARGE: {"allocated": 250, "max": 1000},
    ResourceSize.XLARGE: {"allocated": 500, "max": 2000},
}

# Node count defaults per size
NODE_COUNTS: dict[ResourceSize, dict[str, int]] = {
    ResourceSize.SMALL: {"desired": 2, "min": 1, "max": 5},
    ResourceSize.MEDIUM: {"desired": 3, "min": 2, "max": 10},
    ResourceSize.LARGE: {"desired": 5, "min": 3, "max": 20},
    ResourceSize.XLARGE: {"desired": 8, "min": 5, "max": 50},
}

# Modules directory (relative to this file)
MODULES_DIR = Path(__file__).parent / "modules"


class TerraformProvisioner(Provisioner):
    """
    Terraform-based provisioner for infrastructure resources.

    Translates resource specs into Terraform variables, runs the appropriate
    module via TerraformRunner, and returns structured results.
    """

    def __init__(
        self,
        runner: TerraformRunner | None = None,
        modules_dir: Path | None = None,
        vpc_id: str = "vpc-placeholder",  # Must be configured per environment
    ):
        self._runner = runner or TerraformRunner()
        self._modules_dir = modules_dir or MODULES_DIR
        self._vpc_id = vpc_id

    @property
    def provisioner_type(self) -> ProvisionerType:
        return ProvisionerType.TERRAFORM

    @property
    def supported_kinds(self) -> set[ResourceKind]:
        return {ResourceKind.KUBERNETES_CLUSTER, ResourceKind.DATABASE, ResourceKind.NETWORK, ResourceKind.STORAGE}

    async def validate(self, resource: Resource) -> ProvisionResult:
        """
        Run terraform plan to validate the provisioning will succeed.

        Does NOT create any infrastructure.
        """
        module_path = self._get_module_path(resource)
        if not module_path:
            return ProvisionResult(
                success=False,
                action=ProvisionAction.VALIDATE,
                resource_id=resource.id,
                provisioner_type=self.provisioner_type,
                error=f"No Terraform module found for resource kind: {resource.kind}",
            )

        variables = self._build_variables(resource)

        # Create workspace
        workspace = self._runner.create_workspace(
            resource_id=f"{resource.id}-validate",
            module_path=module_path,
            variables=variables,
        )

        # Run init + plan
        init_result = await self._runner.init(workspace)
        if not init_result.success:
            return ProvisionResult(
                success=False,
                action=ProvisionAction.VALIDATE,
                resource_id=resource.id,
                provisioner_type=self.provisioner_type,
                error=f"Terraform init failed: {init_result.stderr}",
                duration_seconds=init_result.duration_seconds,
            )

        plan_result = await self._runner.plan(workspace)

        return ProvisionResult(
            success=plan_result.success,
            action=ProvisionAction.VALIDATE,
            resource_id=resource.id,
            provisioner_type=self.provisioner_type,
            outputs={"plan_summary": plan_result.plan_summary} if plan_result.plan_summary else {},
            error=plan_result.stderr if not plan_result.success else None,
            duration_seconds=init_result.duration_seconds + plan_result.duration_seconds,
        )

    async def provision(self, resource: Resource) -> ProvisionResult:
        """
        Create infrastructure for a resource via terraform apply.

        Idempotent — if workspace already exists with state, Terraform
        will detect existing resources and only create what's missing.
        """
        module_path = self._get_module_path(resource)
        if not module_path:
            return ProvisionResult(
                success=False,
                action=ProvisionAction.CREATE,
                resource_id=resource.id,
                provisioner_type=self.provisioner_type,
                error=f"No Terraform module found for resource kind: {resource.kind}",
            )

        variables = self._build_variables(resource)

        # Create or reuse workspace
        workspace = self._runner.create_workspace(
            resource_id=resource.id,
            module_path=module_path,
            variables=variables,
        )

        # Init
        init_result = await self._runner.init(workspace)
        if not init_result.success:
            return ProvisionResult(
                success=False,
                action=ProvisionAction.CREATE,
                resource_id=resource.id,
                provisioner_type=self.provisioner_type,
                error=f"Terraform init failed: {init_result.stderr}",
                duration_seconds=init_result.duration_seconds,
            )

        # Apply
        apply_result = await self._runner.apply(workspace)

        provider_resource_id = None
        if apply_result.success and apply_result.outputs:
            provider_resource_id = apply_result.outputs.get("cluster_arn") or apply_result.outputs.get("cluster_id")

        return ProvisionResult(
            success=apply_result.success,
            action=ProvisionAction.CREATE,
            resource_id=resource.id,
            provisioner_type=self.provisioner_type,
            outputs=apply_result.outputs,
            error=apply_result.stderr if not apply_result.success else None,
            duration_seconds=init_result.duration_seconds + apply_result.duration_seconds,
            provider_resource_id=provider_resource_id,
            provider_metadata={
                "workspace_path": apply_result.workspace_path,
                "terraform_state": "local",
            },
        )

    async def update(self, resource: Resource, changes: dict[str, Any]) -> ProvisionResult:
        """
        Update existing infrastructure by re-running terraform apply with new variables.

        Terraform handles the diff — only changed resources are modified.
        """
        module_path = self._get_module_path(resource)
        if not module_path:
            return ProvisionResult(
                success=False,
                action=ProvisionAction.UPDATE,
                resource_id=resource.id,
                provisioner_type=self.provisioner_type,
                error=f"No Terraform module found for resource kind: {resource.kind}",
            )

        # Rebuild variables with changes applied
        variables = self._build_variables(resource)
        variables.update(changes)

        # Reuse existing workspace (preserves state)
        workspace = self._runner.create_workspace(
            resource_id=resource.id,
            module_path=module_path,
            variables=variables,
        )

        # Init (may need to update providers)
        init_result = await self._runner.init(workspace)
        if not init_result.success:
            return ProvisionResult(
                success=False,
                action=ProvisionAction.UPDATE,
                resource_id=resource.id,
                provisioner_type=self.provisioner_type,
                error=f"Terraform init failed: {init_result.stderr}",
                duration_seconds=init_result.duration_seconds,
            )

        # Apply changes
        apply_result = await self._runner.apply(workspace)

        return ProvisionResult(
            success=apply_result.success,
            action=ProvisionAction.UPDATE,
            resource_id=resource.id,
            provisioner_type=self.provisioner_type,
            outputs=apply_result.outputs,
            error=apply_result.stderr if not apply_result.success else None,
            duration_seconds=init_result.duration_seconds + apply_result.duration_seconds,
        )

    async def destroy(self, resource: Resource) -> ProvisionResult:
        """
        Tear down all infrastructure for a resource via terraform destroy.

        Idempotent — if resources don't exist, destroy succeeds with no changes.
        """
        # Check if workspace exists
        if not self._runner.workspace_exists(resource.id):
            logger.info("terraform.destroy.no_workspace", resource_id=resource.id)
            return ProvisionResult(
                success=True,
                action=ProvisionAction.DELETE,
                resource_id=resource.id,
                provisioner_type=self.provisioner_type,
                outputs={"message": "No workspace found — resource may already be destroyed"},
            )

        module_path = self._get_module_path(resource)
        if not module_path:
            return ProvisionResult(
                success=False,
                action=ProvisionAction.DELETE,
                resource_id=resource.id,
                provisioner_type=self.provisioner_type,
                error=f"No Terraform module found for resource kind: {resource.kind}",
            )

        variables = self._build_variables(resource)

        workspace = self._runner.create_workspace(
            resource_id=resource.id,
            module_path=module_path,
            variables=variables,
        )

        # Init
        init_result = await self._runner.init(workspace)
        if not init_result.success:
            return ProvisionResult(
                success=False,
                action=ProvisionAction.DELETE,
                resource_id=resource.id,
                provisioner_type=self.provisioner_type,
                error=f"Terraform init failed: {init_result.stderr}",
                duration_seconds=init_result.duration_seconds,
            )

        # Destroy
        destroy_result = await self._runner.destroy(workspace)

        return ProvisionResult(
            success=destroy_result.success,
            action=ProvisionAction.DELETE,
            resource_id=resource.id,
            provisioner_type=self.provisioner_type,
            outputs={"destroyed": destroy_result.success},
            error=destroy_result.stderr if not destroy_result.success else None,
            duration_seconds=init_result.duration_seconds + destroy_result.duration_seconds,
        )

    async def get_status(self, resource: Resource) -> dict[str, Any]:
        """Get current status by reading Terraform state outputs."""
        if not self._runner.workspace_exists(resource.id):
            return {"status": "not_found", "message": "No Terraform workspace exists"}

        module_path = self._get_module_path(resource)
        if not module_path:
            return {"status": "error", "message": f"No module for kind: {resource.kind}"}

        workspace = self._runner.create_workspace(
            resource_id=resource.id,
            module_path=module_path,
            variables=self._build_variables(resource),
        )

        output_result = await self._runner.output(workspace)
        if output_result.success:
            return {
                "status": "provisioned",
                "outputs": output_result.outputs,
            }

        return {"status": "unknown", "error": output_result.stderr}

    # --- Private helpers ---

    def _get_module_path(self, resource: Resource) -> Path | None:
        """Map a resource kind to its Terraform module directory."""
        module_map: dict[ResourceKind, str] = {
            ResourceKind.KUBERNETES_CLUSTER: "eks-cluster",
            ResourceKind.DATABASE: "rds-instance",
            ResourceKind.NETWORK: "vpc-network",
            ResourceKind.STORAGE: "s3-bucket",
        }

        module_name = module_map.get(resource.kind)
        if not module_name:
            return None

        path = self._modules_dir / module_name
        return path if path.exists() else None

    def _build_variables(self, resource: Resource) -> dict[str, Any]:
        """
        Translate a platform Resource into Terraform variables.

        Applies Well-Architected defaults based on environment and size.
        """
        if resource.kind == ResourceKind.KUBERNETES_CLUSTER:
            return self._build_eks_variables(resource)
        if resource.kind == ResourceKind.DATABASE:
            return self._build_rds_variables(resource)
        if resource.kind == ResourceKind.NETWORK:
            return self._build_vpc_variables(resource)
        if resource.kind == ResourceKind.STORAGE:
            return self._build_s3_variables(resource)

        # Generic fallback
        return {
            "team": resource.team,
            "environment": resource.environment,
            "region": resource.region,
            "tags": self._build_tags(resource),
        }

    def _build_eks_variables(self, resource: Resource) -> dict[str, Any]:
        """Build Terraform variables for an EKS cluster."""
        # Get instance types for the requested size
        instance_types = INSTANCE_TYPES.get(ResourceKind.KUBERNETES_CLUSTER, {}).get(resource.size, ["m6g.large"])

        # Get node counts
        node_counts = NODE_COUNTS.get(resource.size, NODE_COUNTS[ResourceSize.MEDIUM])

        # Extract spec overrides
        spec = resource.spec if isinstance(resource.spec, dict) else {}
        k8s_version = spec.get("kubernetes_version", "1.29")
        node_count_override = spec.get("node_count")
        max_nodes_override = spec.get("max_nodes")
        min_nodes_override = spec.get("min_nodes")

        # Determine capacity type based on environment
        capacity_type = "ON_DEMAND"
        if resource.environment != Environment.PRODUCTION:
            capacity_type = "SPOT"  # Cost optimization for non-prod

        # Private endpoint for production, optional public for dev
        endpoint_public_access = resource.environment == Environment.DEVELOPMENT

        variables = {
            "cluster_name": f"platform-{resource.team}-{resource.id}",
            "kubernetes_version": k8s_version,
            "vpc_id": self._vpc_id,
            "endpoint_public_access": endpoint_public_access,
            "cluster_log_types": ["api", "audit", "authenticator", "controllerManager", "scheduler"],
            "node_instance_types": instance_types,
            "node_desired_count": node_count_override or node_counts["desired"],
            "node_min_count": min_nodes_override or node_counts["min"],
            "node_max_count": max_nodes_override or node_counts["max"],
            "node_disk_size_gb": 50 if resource.size in (ResourceSize.SMALL, ResourceSize.MEDIUM) else 100,
            "capacity_type": capacity_type,
            "node_labels": {
                "environment": resource.environment,
                "team": resource.team,
                "managed-by": "platform",
            },
            "team": resource.team,
            "environment": resource.environment,
            "region": resource.region,
            "tags": self._build_tags(resource),
        }

        return variables

    def _build_rds_variables(self, resource: Resource) -> dict[str, Any]:
        """Build Terraform variables for an RDS database."""
        spec = resource.spec if isinstance(resource.spec, dict) else {}

        # Engine and version
        engine = spec.get("engine", "postgres")
        engine_version = spec.get("engine_version", spec.get("version", "15"))

        # Instance class based on size
        instance_class = RDS_INSTANCE_CLASSES.get(resource.size, "db.r6g.large")

        # Storage based on size
        storage = RDS_STORAGE.get(resource.size, RDS_STORAGE[ResourceSize.MEDIUM])
        allocated_storage = spec.get("storage_gb", storage["allocated"])
        max_storage = storage["max"]

        # Environment-specific defaults
        multi_az = resource.environment == Environment.PRODUCTION
        deletion_protection = resource.environment == Environment.PRODUCTION

        backup_retention = {
            Environment.PRODUCTION: 30,
            Environment.STAGING: 7,
            Environment.DEVELOPMENT: 3,
        }.get(resource.environment, 7)

        # Spec overrides
        if spec.get("high_availability") is not None:
            multi_az = spec["high_availability"]
        if spec.get("backup_retention_days") is not None:
            backup_retention = spec["backup_retention_days"]

        variables = {
            "db_identifier": f"platform-{resource.team}-{resource.id}",
            "db_name": spec.get("db_name", resource.team.replace("-", "_")),
            "engine": engine,
            "engine_version": engine_version,
            "instance_class": instance_class,
            "allocated_storage_gb": allocated_storage,
            "max_allocated_storage_gb": max_storage,
            "port": spec.get("port", 5432 if "postgres" in engine else 3306),
            "vpc_id": self._vpc_id,
            "multi_az": multi_az,
            "backup_retention_days": backup_retention,
            "deletion_protection": deletion_protection,
            "environment": resource.environment,
            "team": resource.team,
            "tags": self._build_tags(resource),
        }

        return variables

    def _build_vpc_variables(self, resource: Resource) -> dict[str, Any]:
        """Build Terraform variables for a VPC network."""
        spec = resource.spec if isinstance(resource.spec, dict) else {}

        # Environment-specific defaults
        single_nat = resource.environment != Environment.PRODUCTION
        azs = 3 if resource.environment == Environment.PRODUCTION else 2

        variables = {
            "vpc_name": f"platform-{resource.team}-{resource.id}",
            "cidr_block": spec.get("cidr_block", "10.0.0.0/16"),
            "availability_zones": spec.get("availability_zones", azs),
            "single_nat_gateway": spec.get("single_nat_gateway", single_nat),
            "enable_flow_logs": True,
            "vpc_endpoints": spec.get("vpc_endpoints", ["s3", "dynamodb"]),
            "region": resource.region,
            "team": resource.team,
            "environment": resource.environment,
            "tags": self._build_tags(resource),
        }

        return variables

    def _build_s3_variables(self, resource: Resource) -> dict[str, Any]:
        """Build Terraform variables for an S3 bucket."""
        spec = resource.spec if isinstance(resource.spec, dict) else {}

        variables = {
            "bucket_name": f"platform-{resource.team}-{resource.id}",
            "versioning_enabled": spec.get("versioning_enabled", True),
            "lifecycle_rules_enabled": spec.get("lifecycle_rules", True),
            "lifecycle_transition_days": spec.get("lifecycle_transition_days", 90),
            "access_logging_enabled": spec.get("access_logging_enabled", True),
            "team": resource.team,
            "environment": resource.environment,
            "tags": self._build_tags(resource),
        }

        return variables

    def _build_tags(self, resource: Resource) -> dict[str, str]:
        """Build standard tags for cost allocation and governance."""
        tags = {
            "Team": resource.team,
            "Environment": resource.environment,
            "ManagedBy": "platform-as-a-service",
            "ResourceId": resource.id,
            "ResourceKind": resource.kind,
        }

        # Add cost center if available
        if resource.metadata.cost_tags.cost_center:
            tags["CostCenter"] = resource.metadata.cost_tags.cost_center

        # Add project if available
        if resource.metadata.cost_tags.project:
            tags["Project"] = resource.metadata.cost_tags.project

        return tags
