"""Storage resource model — S3 buckets, EFS, persistent volumes."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from core.models.base import Environment, Resource, ResourceKind, ResourceMetadata, ResourceSize


class StorageType(StrEnum):
    """Types of storage resources."""

    OBJECT_STORE = "object_store"  # S3 / GCS
    FILE_SYSTEM = "file_system"  # EFS / FSx
    BLOCK_STORAGE = "block_storage"  # EBS / Persistent Disks


class StorageClass(StrEnum):
    """Storage classes — cost vs access tradeoffs."""

    STANDARD = "standard"
    INFREQUENT_ACCESS = "infrequent_access"
    ARCHIVE = "archive"


class StorageSpec(BaseModel):
    """Storage specification."""

    storage_type: StorageType = StorageType.OBJECT_STORE
    storage_class: StorageClass = StorageClass.STANDARD
    size_gb: int | None = None  # None for object stores (unlimited)
    versioning_enabled: bool = True
    lifecycle_rules: bool = True
    lifecycle_transition_days: int = 90  # Move to IA after N days
    replication_enabled: bool = False
    replication_region: str | None = None
    access_logging_enabled: bool = True
    public_access_blocked: bool = True


class StorageAppliedDefaults(BaseModel):
    """Defaults applied by the Well-Architected policy engine for storage."""

    encryption_at_rest: bool = True
    encryption_key_type: str = "aws-kms"  # aws-kms | aws-managed | customer-managed
    versioning: bool = True
    access_logging: bool = True
    public_access_blocked: bool = True
    lifecycle_policies: bool = True
    mfa_delete: bool = False  # Only for production critical data
    cross_region_replication: bool = False
    object_lock: bool = False  # For compliance/regulatory requirements
    cost_tags: list[str] = Field(default_factory=list)


class Storage(Resource):
    """
    Storage resource.

    Provisions S3/EFS/Block storage with Well-Architected defaults:
    - Encryption at rest (KMS)
    - Versioning enabled
    - Public access blocked by default
    - Access logging
    - Lifecycle policies for cost optimization
    """

    kind: ResourceKind = ResourceKind.STORAGE
    spec: StorageSpec = Field(default_factory=StorageSpec)  # type: ignore[assignment]
    applied_defaults: StorageAppliedDefaults = Field(  # type: ignore[assignment]
        default_factory=StorageAppliedDefaults
    )

    @classmethod
    def create(
        cls,
        team: str,
        environment: Environment,
        region: str,
        size: ResourceSize = ResourceSize.MEDIUM,
        metadata: ResourceMetadata | None = None,
        spec: StorageSpec | None = None,
    ) -> Storage:
        """Factory method to create storage with sensible defaults."""
        if metadata is None:
            metadata = ResourceMetadata(
                created_by="system",
                cost_tags={"team": team, "environment": environment, "managed_by": "platform"},  # type: ignore[arg-type]
            )

        storage = cls(
            team=team,
            environment=environment,
            region=region,
            size=size,
            metadata=metadata,
            spec=spec or StorageSpec(),
        )

        # Apply cost tags
        storage.applied_defaults.cost_tags = [
            f"team:{team}",
            f"env:{environment}",
            "managed-by:platform",
        ]

        # Production gets stricter controls
        if environment == Environment.PRODUCTION:
            storage.applied_defaults.mfa_delete = True
            storage.applied_defaults.encryption_key_type = "customer-managed"
            storage.spec.replication_enabled = True

        return storage
