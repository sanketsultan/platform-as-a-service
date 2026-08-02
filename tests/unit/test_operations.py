"""Unit tests for the operations layer."""

from datetime import UTC, datetime, timedelta

import pytest

from core.models.base import (
    CostTags,
    Environment,
    Resource,
    ResourceKind,
    ResourceMetadata,
    ResourceSize,
    ResourceStatus,
)
from operations import create_default_runner
from operations.compliance_scanner import ComplianceScanner
from operations.cost_optimizer import CostOptimizer
from operations.drift_detector import DriftDetector
from operations.ttl_enforcer import TTLEnforcer


def _make_resource(
    environment: Environment = Environment.DEVELOPMENT,
    kind: ResourceKind = ResourceKind.DATABASE,
    size: ResourceSize = ResourceSize.SMALL,
    status: ResourceStatus = ResourceStatus.READY,
    ttl_hours: int | None = 48,
    created_hours_ago: int = 0,
    cost_center: str | None = None,
) -> Resource:
    """Create a resource for testing."""
    r = Resource(
        kind=kind,
        team="test-team",
        environment=environment,
        region="us-east-1",
        size=size,
        metadata=ResourceMetadata(
            created_by="test",
            cost_tags=CostTags(
                team="test-team",
                environment=environment,
                cost_center=cost_center,
            ),
            ttl_hours=ttl_hours,
        ),
    )
    r.status = status
    if created_hours_ago:
        r.created_at = datetime.now(UTC) - timedelta(hours=created_hours_ago)
    return r


class TestTTLEnforcer:
    """Test TTL enforcement."""

    @pytest.mark.asyncio
    async def test_fresh_resource_no_findings(self):
        """Resource within TTL should have no findings."""
        resource = _make_resource(ttl_hours=48, created_hours_ago=1)
        enforcer = TTLEnforcer()
        result = await enforcer.run([resource])

        assert result.success
        assert len(result.findings) == 0

    @pytest.mark.asyncio
    async def test_expired_resource_flagged(self):
        """Resource past TTL should be flagged for decommission."""
        resource = _make_resource(ttl_hours=24, created_hours_ago=30)
        enforcer = TTLEnforcer()
        result = await enforcer.run([resource])

        assert len(result.findings) == 1
        assert result.findings[0].action == "decommission"
        assert result.findings[0].severity == "medium"

    @pytest.mark.asyncio
    async def test_expiring_soon_warning(self):
        """Resource expiring within 24h should get a warning."""
        resource = _make_resource(ttl_hours=48, created_hours_ago=30)
        enforcer = TTLEnforcer()
        result = await enforcer.run([resource])

        assert len(result.findings) == 1
        assert result.findings[0].action == "alert"
        assert "expires in" in result.findings[0].finding

    @pytest.mark.asyncio
    async def test_production_skipped(self):
        """Production resources should be skipped (no TTL)."""
        resource = _make_resource(environment=Environment.PRODUCTION)
        enforcer = TTLEnforcer()
        result = await enforcer.run([resource])

        assert result.resources_scanned == 0
        assert len(result.findings) == 0

    @pytest.mark.asyncio
    async def test_deleted_resources_skipped(self):
        """Already deleted resources should be skipped."""
        resource = _make_resource(status=ResourceStatus.DELETED)
        enforcer = TTLEnforcer()
        result = await enforcer.run([resource])

        assert result.resources_scanned == 0


class TestDriftDetector:
    """Test drift detection."""

    @pytest.mark.asyncio
    async def test_compliant_resource_no_drift(self):
        """Resource with all tags should show no drift."""
        resource = _make_resource()
        detector = DriftDetector()
        result = await detector.run([resource])

        assert result.success
        assert len(result.findings) == 0

    @pytest.mark.asyncio
    async def test_missing_tags_detected(self):
        """Resource with missing tags should be flagged."""
        resource = _make_resource()
        resource.metadata.cost_tags.team = ""  # Remove team tag
        detector = DriftDetector()
        result = await detector.run([resource])

        assert len(result.findings) == 1
        assert "Missing mandatory tags" in result.findings[0].finding
        assert result.findings[0].auto_remediated

    @pytest.mark.asyncio
    async def test_only_ready_resources_scanned(self):
        """Only READY resources should be scanned."""
        resource = _make_resource(status=ResourceStatus.PROVISIONING)
        detector = DriftDetector()
        result = await detector.run([resource])

        assert result.resources_scanned == 0


class TestComplianceScanner:
    """Test compliance scanning."""

    @pytest.mark.asyncio
    async def test_compliant_resource_passes(self):
        """A properly configured resource should be compliant."""
        resource = _make_resource(
            environment=Environment.PRODUCTION,
            cost_center="eng-001",
        )
        scanner = ComplianceScanner()
        result = await scanner.run([resource])

        assert result.success
        assert result.metadata["compliant"] == 1

    @pytest.mark.asyncio
    async def test_only_ready_resources_scanned(self):
        """Only READY resources should be compliance-scanned."""
        r1 = _make_resource(status=ResourceStatus.READY)
        r2 = _make_resource(status=ResourceStatus.PROVISIONING)
        scanner = ComplianceScanner()
        result = await scanner.run([r1, r2])

        assert result.resources_scanned == 1


class TestCostOptimizer:
    """Test cost optimization."""

    @pytest.mark.asyncio
    async def test_oversized_dev_resource_flagged(self):
        """Large dev resource should be flagged for right-sizing."""
        resource = _make_resource(size=ResourceSize.LARGE)
        optimizer = CostOptimizer()
        result = await optimizer.run([resource])

        oversized = [f for f in result.findings if "oversized" in f.finding.lower() or "recommend" in f.finding.lower()]
        assert len(oversized) >= 1
        assert result.metadata["potential_monthly_savings_usd"] > 0

    @pytest.mark.asyncio
    async def test_production_missing_cost_center(self):
        """Production without cost center should be flagged."""
        resource = _make_resource(
            environment=Environment.PRODUCTION,
            cost_center=None,
        )
        optimizer = CostOptimizer()
        result = await optimizer.run([resource])

        cost_findings = [f for f in result.findings if "cost center" in f.finding.lower()]
        assert len(cost_findings) == 1

    @pytest.mark.asyncio
    async def test_non_prod_without_ttl_flagged(self):
        """Non-production resource without TTL gets a recommendation."""
        resource = _make_resource(ttl_hours=None)
        optimizer = CostOptimizer()
        result = await optimizer.run([resource])

        ttl_findings = [f for f in result.findings if "TTL" in f.finding]
        assert len(ttl_findings) == 1

    @pytest.mark.asyncio
    async def test_estimates_monthly_costs(self):
        """Should produce monthly cost estimates."""
        resources = [
            _make_resource(kind=ResourceKind.DATABASE, size=ResourceSize.MEDIUM),
            _make_resource(kind=ResourceKind.KUBERNETES_CLUSTER, size=ResourceSize.MEDIUM),
        ]
        optimizer = CostOptimizer()
        result = await optimizer.run(resources)

        assert result.metadata["total_estimated_monthly_usd"] > 0


class TestOperationsRunner:
    """Test the operations runner."""

    @pytest.mark.asyncio
    async def test_default_runner_has_all_operations(self):
        runner = create_default_runner()
        ops = runner.list_operations()
        names = [op["name"] for op in ops]

        assert "drift_detector" in names
        assert "ttl_enforcer" in names
        assert "compliance_scanner" in names
        assert "cost_optimizer" in names

    @pytest.mark.asyncio
    async def test_run_all_operations(self):
        runner = create_default_runner()
        resources = [_make_resource()]
        results = await runner.run_all(resources)

        assert len(results) == 4
        for result in results:
            assert result.completed_at is not None

    @pytest.mark.asyncio
    async def test_run_nonexistent_operation(self):
        runner = create_default_runner()
        result = await runner.run_operation("nonexistent", [])

        assert not result.success
        assert "not found" in result.errors[0]
