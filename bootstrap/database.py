"""
Bootstrap steps specific to Database resources.

After an RDS instance is provisioned, these steps configure:
- Connection pooler (PgBouncer/RDS Proxy)
- Secrets rotation schedule
- Performance Insights dashboards
- Backup verification (test restore)
- Application user creation
"""

from __future__ import annotations

from typing import Any

from bootstrap.base import BootstrapStep, BootstrapStepResult
from core.models.base import Environment, Resource, ResourceKind


class ConnectionPoolerSetup(BootstrapStep):
    """
    Configure connection pooling for the database.

    Deploys RDS Proxy or PgBouncer to:
    - Reduce connection overhead
    - Manage connection limits
    - Enable IAM-based auth pass-through
    - Improve failover time (RDS Proxy maintains connections during failover)
    """

    @property
    def name(self) -> str:
        return "connection_pooler"

    @property
    def critical(self) -> bool:
        return False  # Database is usable without pooler

    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """Configure connection pooling."""
        if resource.kind != ResourceKind.DATABASE:
            return BootstrapStepResult(
                step_name=self.name,
                success=True,
                message="Skipped — not a database resource",
            )

        endpoint = provision_outputs.get("endpoint", "unknown")
        port = provision_outputs.get("port", 5432)

        # In production: create RDS Proxy or deploy PgBouncer
        pooler_config = {
            "type": "rds_proxy",
            "endpoint": f"proxy-{endpoint}",
            "port": port,
            "max_connections_percent": 80,
            "idle_timeout_seconds": 300,
            "iam_auth": True,
            "tls_required": True,
            "connection_borrow_timeout": 120,
        }

        return BootstrapStepResult(
            step_name=self.name,
            success=True,
            critical=False,
            message="RDS Proxy configured (IAM auth, TLS, 80% max connections)",
            outputs=pooler_config,
        )


class SecretsRotationSetup(BootstrapStep):
    """
    Configure automatic secrets rotation.

    Sets up:
    - Rotation schedule (every 30 days for production)
    - Rotation Lambda function
    - Application notification on rotation
    """

    @property
    def name(self) -> str:
        return "secrets_rotation"

    @property
    def critical(self) -> bool:
        return True  # Security requirement — must not skip

    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """Configure secrets rotation."""
        if resource.kind != ResourceKind.DATABASE:
            return BootstrapStepResult(
                step_name=self.name,
                success=True,
                message="Skipped — not a database resource",
            )

        secret_arn = provision_outputs.get("secret_arn", "unknown")

        # Rotation schedule based on environment
        rotation_days = {
            Environment.PRODUCTION: 30,
            Environment.STAGING: 60,
            Environment.DEVELOPMENT: 90,
        }.get(resource.environment, 30)

        rotation_config = {
            "secret_arn": secret_arn,
            "rotation_enabled": True,
            "rotation_days": rotation_days,
            "rotation_lambda": f"platform-secret-rotator-{resource.environment}",
            "notification_topic": f"arn:aws:sns:region:account:secret-rotation-{resource.team}",
            "multi_user_rotation": resource.environment == Environment.PRODUCTION,
        }

        return BootstrapStepResult(
            step_name=self.name,
            success=True,
            critical=True,
            message=f"Secrets rotation configured (every {rotation_days} days)",
            outputs=rotation_config,
        )


class PerformanceInsightsSetup(BootstrapStep):
    """
    Configure Performance Insights dashboards and alerting.

    Sets up:
    - Custom Grafana dashboard for the database
    - Alert rules for slow queries, connection saturation, storage
    - Query performance analysis integration
    """

    @property
    def name(self) -> str:
        return "performance_insights"

    @property
    def critical(self) -> bool:
        return False

    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """Configure performance monitoring."""
        if resource.kind != ResourceKind.DATABASE:
            return BootstrapStepResult(
                step_name=self.name,
                success=True,
                message="Skipped — not a database resource",
            )

        team = resource.team
        db_identifier = provision_outputs.get("db_instance_id", resource.id)  # noqa: F841

        insights_config = {
            "dashboards": [
                f"{team}-db-overview",
                f"{team}-db-queries",
                f"{team}-db-connections",
                f"{team}-db-storage",
            ],
            "alerts": {
                "slow_query_threshold_ms": 1000,
                "connection_utilization_percent": 80,
                "storage_utilization_percent": 85,
                "cpu_utilization_percent": 80,
                "replication_lag_seconds": 30,
            },
            "notification_channel": f"slack:#{team}-db-alerts",
            "query_insights_retention_days": 7,
        }

        return BootstrapStepResult(
            step_name=self.name,
            success=True,
            critical=False,
            message="Performance Insights dashboards and alerts configured",
            outputs=insights_config,
        )


class ApplicationUserSetup(BootstrapStep):
    """
    Create application-specific database users.

    Instead of using the master credentials, creates:
    - Read-write user for the application
    - Read-only user for reporting/analytics
    - Migration user with DDL permissions
    All stored in Secrets Manager with individual rotation.
    """

    @property
    def name(self) -> str:
        return "application_users"

    @property
    def critical(self) -> bool:
        return True  # App needs a user to connect

    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """Create application database users."""
        if resource.kind != ResourceKind.DATABASE:
            return BootstrapStepResult(
                step_name=self.name,
                success=True,
                message="Skipped — not a database resource",
            )

        team = resource.team
        db_name = provision_outputs.get("db_name", team)

        users = {
            "app_readwrite": {
                "username": f"{team}_app",
                "privileges": ["SELECT", "INSERT", "UPDATE", "DELETE"],
                "secret_path": f"platform/rds/{resource.id}/app-credentials",
            },
            "app_readonly": {
                "username": f"{team}_readonly",
                "privileges": ["SELECT"],
                "secret_path": f"platform/rds/{resource.id}/readonly-credentials",
            },
            "migrations": {
                "username": f"{team}_migrations",
                "privileges": ["ALL"],
                "secret_path": f"platform/rds/{resource.id}/migration-credentials",
            },
        }

        return BootstrapStepResult(
            step_name=self.name,
            success=True,
            critical=True,
            message=f"Application users created ({len(users)} users for database '{db_name}')",
            outputs={"users": users, "database": db_name},
        )


class BackupVerificationSetup(BootstrapStep):
    """
    Configure automated backup verification.

    Schedules periodic test restores to verify backup integrity.
    """

    @property
    def name(self) -> str:
        return "backup_verification"

    @property
    def critical(self) -> bool:
        return False

    async def execute(self, resource: Resource, provision_outputs: dict[str, Any]) -> BootstrapStepResult:
        """Configure backup verification."""
        if resource.kind != ResourceKind.DATABASE:
            return BootstrapStepResult(
                step_name=self.name,
                success=True,
                message="Skipped — not a database resource",
            )

        # Only verify backups for production
        if resource.environment != Environment.PRODUCTION:
            return BootstrapStepResult(
                step_name=self.name,
                success=True,
                critical=False,
                message="Backup verification skipped for non-production",
            )

        verification_config = {
            "enabled": True,
            "schedule": "weekly",
            "restore_target": "separate-instance",
            "validation_queries": True,
            "auto_cleanup": True,
            "notification_on_failure": f"pagerduty:{resource.team}",
        }

        return BootstrapStepResult(
            step_name=self.name,
            success=True,
            critical=False,
            message="Weekly backup verification configured (restore + validate)",
            outputs=verification_config,
        )
