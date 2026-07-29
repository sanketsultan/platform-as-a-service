"""Database resource model."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from core.models.base import Environment, Resource, ResourceKind, ResourceMetadata, ResourceSize


class DatabaseEngine(StrEnum):
    """Supported database engines."""

    POSTGRESQL = "postgresql"
    MYSQL = "mysql"
    AURORA_POSTGRESQL = "aurora-postgresql"
    AURORA_MYSQL = "aurora-mysql"


class DatabaseSpec(BaseModel):
    """Database specification."""

    engine: DatabaseEngine = DatabaseEngine.POSTGRESQL
    engine_version: str = "15"
    storage_gb: int = 100
    max_connections: int | None = None  # Auto-calculated based on size
    high_availability: bool = True
    read_replicas: int = 0
    backup_retention_days: int = 7
    enable_performance_insights: bool = True
    enable_connection_pooling: bool = True
    maintenance_window: str = "sun:03:00-sun:04:00"


class DatabaseAppliedDefaults(BaseModel):
    """Defaults applied by the Well-Architected policy engine for databases."""

    multi_az: bool = True
    encryption_at_rest: bool = True
    encryption_in_transit: bool = True
    automated_backups: bool = True
    backup_retention_days: int = 7
    deletion_protection: bool = True
    storage_encrypted: bool = True
    iam_authentication: bool = True
    connection_pooling: bool = True
    performance_insights: bool = True
    enhanced_monitoring: bool = True
    audit_logging: bool = True
    cost_tags: list[str] = Field(default_factory=list)


class Database(Resource):
    """
    Database resource.

    Provisions an RDS/Aurora/Cloud SQL instance with Well-Architected defaults:
    - Encryption at rest and in transit
    - Multi-AZ for production
    - Automated backups with retention
    - Connection pooling
    - Performance insights
    - IAM authentication
    """

    kind: ResourceKind = ResourceKind.DATABASE
    spec: DatabaseSpec = Field(default_factory=DatabaseSpec)  # type: ignore[assignment]
    applied_defaults: DatabaseAppliedDefaults = Field(  # type: ignore[assignment]
        default_factory=DatabaseAppliedDefaults
    )

    @classmethod
    def create(
        cls,
        team: str,
        environment: Environment,
        region: str,
        size: ResourceSize = ResourceSize.MEDIUM,
        metadata: ResourceMetadata | None = None,
        spec: DatabaseSpec | None = None,
    ) -> Database:
        """Factory method to create a database with sensible defaults."""
        if metadata is None:
            metadata = ResourceMetadata(
                created_by="system",
                cost_tags={"team": team, "environment": environment, "managed_by": "platform"},  # type: ignore[arg-type]
            )

        db = cls(
            team=team,
            environment=environment,
            region=region,
            size=size,
            metadata=metadata,
            spec=spec or DatabaseSpec(),
        )

        # Apply cost tags
        db.applied_defaults.cost_tags = [
            f"team:{team}",
            f"env:{environment}",
            "managed-by:platform",
        ]

        # Environment-specific defaults
        if environment == Environment.PRODUCTION:
            db.spec.high_availability = True
            db.spec.backup_retention_days = 30
            db.applied_defaults.backup_retention_days = 30
            db.applied_defaults.deletion_protection = True
        else:
            db.spec.high_availability = False
            db.spec.backup_retention_days = 3
            db.applied_defaults.backup_retention_days = 3
            db.applied_defaults.deletion_protection = False
            db.applied_defaults.multi_az = False

        # Size-based connection limits
        size_connections = {
            ResourceSize.SMALL: 50,
            ResourceSize.MEDIUM: 200,
            ResourceSize.LARGE: 500,
            ResourceSize.XLARGE: 1000,
        }
        db.spec.max_connections = size_connections.get(size, 200)

        return db
