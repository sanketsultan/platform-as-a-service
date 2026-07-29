"""
Integration tests for the full provisioning flow.

Tests the orchestrator end-to-end with the MockProvisioner and real bootstrap layer,
verifying state transitions, event emission, and the complete lifecycle.
"""

import pytest

from bootstrap import create_default_bootstrapper
from core.events import EventBus, EventType
from core.models.base import (
    CostTags,
    Environment,
    Resource,
    ResourceKind,
    ResourceMetadata,
    ResourceSize,
    ResourceStatus,
)
from core.orchestrator import ResourceOrchestrator
from provisioners.base import create_default_registry


@pytest.fixture
def event_bus():
    """Fresh event bus for each test."""
    return EventBus()


@pytest.fixture
def orchestrator(event_bus):
    """Create an orchestrator with mock provisioner and real bootstrapper."""
    registry = create_default_registry()
    bootstrapper = create_default_bootstrapper()
    return ResourceOrchestrator(
        provisioner_registry=registry,
        event_bus=event_bus,
        bootstrapper=bootstrapper,
    )


def _make_production_cluster() -> Resource:
    """Create a production cluster resource for testing."""
    return Resource(
        kind=ResourceKind.KUBERNETES_CLUSTER,
        team="payments",
        environment=Environment.PRODUCTION,
        region="us-east-1",
        size=ResourceSize.MEDIUM,
        metadata=ResourceMetadata(
            created_by="test-user",
            cost_tags=CostTags(
                team="payments",
                environment="production",
                cost_center="eng-001",
                project="payments-v2",
            ),
        ),
    )


def _make_dev_database() -> Resource:
    """Create a development database resource for testing."""
    return Resource(
        kind=ResourceKind.DATABASE,
        team="orders",
        environment=Environment.DEVELOPMENT,
        region="us-west-2",
        size=ResourceSize.SMALL,
        metadata=ResourceMetadata(
            created_by="dev-user",
            cost_tags=CostTags(
                team="orders",
                environment="development",
            ),
            ttl_hours=48,
        ),
    )


class TestSubmitRequest:
    """Test the submit_request flow (validation → WA → quota → approval)."""

    @pytest.mark.asyncio
    async def test_production_cluster_requires_manual_approval(self, orchestrator):
        """Production K8s clusters require manual approval."""
        resource = _make_production_cluster()
        result = await orchestrator.submit_request(resource, actor="developer")

        assert result.success
        # Production clusters need manual approval (high-risk + large)
        assert resource.status == ResourceStatus.VALIDATED
        assert "awaiting manual approval" in result.message

    @pytest.mark.asyncio
    async def test_dev_database_auto_approved(self, orchestrator):
        """Small dev resources are auto-approved."""
        resource = _make_dev_database()
        result = await orchestrator.submit_request(resource, actor="developer")

        assert result.success
        assert resource.status == ResourceStatus.APPROVED
        assert "approved" in result.message.lower()

    @pytest.mark.asyncio
    async def test_invalid_region_fails_validation(self, orchestrator):
        """Invalid region fails at structural validation."""
        resource = Resource(
            kind=ResourceKind.DATABASE,
            team="payments",
            environment=Environment.DEVELOPMENT,
            region="invalid-region",
            size=ResourceSize.SMALL,
            metadata=ResourceMetadata(
                created_by="test",
                cost_tags=CostTags(team="payments", environment="development"),
                ttl_hours=24,
            ),
        )

        result = await orchestrator.submit_request(resource)

        assert not result.success
        assert result.step == "validation"
        assert "not supported" in result.error

    @pytest.mark.asyncio
    async def test_oversized_dev_fails_well_architected(self, orchestrator):
        """Large dev resources fail cost optimization pillar."""
        resource = Resource(
            kind=ResourceKind.KUBERNETES_CLUSTER,
            team="test-team",
            environment=Environment.DEVELOPMENT,
            region="us-east-1",
            size=ResourceSize.LARGE,
            metadata=ResourceMetadata(
                created_by="test",
                cost_tags=CostTags(team="test-team", environment="development"),
                ttl_hours=24,
            ),
        )

        result = await orchestrator.submit_request(resource)

        assert not result.success
        assert result.step == "well_architected"

    @pytest.mark.asyncio
    async def test_events_emitted_on_success(self, orchestrator, event_bus):
        """Successful submission emits the right events."""
        resource = _make_dev_database()
        await orchestrator.submit_request(resource, actor="tester")

        events = event_bus.get_events(resource_id=resource.id)
        event_types = [e.type for e in events]

        assert EventType.RESOURCE_REQUESTED in event_types
        assert EventType.RESOURCE_VALIDATED in event_types
        assert EventType.POLICY_VALIDATION_PASSED in event_types

    @pytest.mark.asyncio
    async def test_events_emitted_on_failure(self, orchestrator, event_bus):
        """Failed validation still emits the request event."""
        resource = Resource(
            kind=ResourceKind.DATABASE,
            team="x",
            environment=Environment.DEVELOPMENT,
            region="bad-region",
            size=ResourceSize.SMALL,
            metadata=ResourceMetadata(
                created_by="test",
                cost_tags=CostTags(team="x", environment="development"),
                ttl_hours=24,
            ),
        )

        await orchestrator.submit_request(resource)

        events = event_bus.get_events(resource_id=resource.id)
        event_types = [e.type for e in events]
        assert EventType.RESOURCE_REQUESTED in event_types
        assert EventType.POLICY_VALIDATION_FAILED in event_types


class TestManualApproval:
    """Test the manual approval flow."""

    @pytest.mark.asyncio
    async def test_approve_validated_resource(self, orchestrator):
        """Can approve a resource in VALIDATED state."""
        resource = _make_production_cluster()
        await orchestrator.submit_request(resource)
        assert resource.status == ResourceStatus.VALIDATED

        result = await orchestrator.approve(resource, actor="platform-admin")

        assert result.success
        assert resource.status == ResourceStatus.APPROVED

    @pytest.mark.asyncio
    async def test_cannot_approve_non_validated(self, orchestrator):
        """Cannot approve a resource that isn't in VALIDATED state."""
        resource = _make_dev_database()
        await orchestrator.submit_request(resource)
        # Dev database is auto-approved → already APPROVED
        assert resource.status == ResourceStatus.APPROVED

        result = await orchestrator.approve(resource, actor="admin")
        assert not result.success
        assert "must be 'validated'" in result.error


class TestProvisioning:
    """Test the provisioning flow (APPROVED → READY)."""

    @pytest.mark.asyncio
    async def test_full_provisioning_flow(self, orchestrator, event_bus):
        """End-to-end: submit → approve → provision → READY."""
        resource = _make_dev_database()

        # Submit (auto-approves for dev)
        submit_result = await orchestrator.submit_request(resource, actor="dev")
        assert submit_result.success
        assert resource.status == ResourceStatus.APPROVED

        # Provision
        provision_result = await orchestrator.start_provisioning(resource, actor="system")
        assert provision_result.success
        assert resource.status == ResourceStatus.READY
        assert resource.ready_at is not None

        # Verify bootstrap ran
        assert len(provision_result.bootstrap_results) >= 6  # Common + resource-specific steps
        for step_result in provision_result.bootstrap_results:
            assert step_result["success"]

        # Verify events
        events = event_bus.get_events(resource_id=resource.id)
        event_types = [e.type for e in events]
        assert EventType.RESOURCE_PROVISIONING_STARTED in event_types
        assert EventType.RESOURCE_PROVISIONING_COMPLETED in event_types
        assert EventType.RESOURCE_BOOTSTRAPPING_STARTED in event_types
        assert EventType.RESOURCE_READY in event_types

    @pytest.mark.asyncio
    async def test_cannot_provision_non_approved(self, orchestrator):
        """Cannot provision a resource that isn't approved."""
        resource = _make_production_cluster()
        await orchestrator.submit_request(resource)
        # Production cluster needs manual approval → stays VALIDATED
        assert resource.status == ResourceStatus.VALIDATED

        result = await orchestrator.start_provisioning(resource)
        assert not result.success
        assert "must be 'approved'" in result.error

    @pytest.mark.asyncio
    async def test_provision_result_contains_outputs(self, orchestrator):
        """Provisioning (mock) produces outputs."""
        resource = _make_dev_database()
        await orchestrator.submit_request(resource)

        result = await orchestrator.start_provisioning(resource)
        assert result.success
        assert result.provision_result is not None
        assert result.provision_result.outputs  # Mock generates outputs


class TestDecommissioning:
    """Test the decommission flow."""

    @pytest.mark.asyncio
    async def test_decommission_ready_resource(self, orchestrator, event_bus):
        """Can decommission a READY resource."""
        resource = _make_dev_database()
        await orchestrator.submit_request(resource)
        await orchestrator.start_provisioning(resource)
        assert resource.status == ResourceStatus.READY

        result = await orchestrator.decommission(resource, actor="admin")
        assert result.success
        assert resource.status == ResourceStatus.DELETED
        assert resource.deleted_at is not None

        events = event_bus.get_events(resource_id=resource.id)
        event_types = [e.type for e in events]
        assert EventType.RESOURCE_DECOMMISSIONING_STARTED in event_types
        assert EventType.RESOURCE_DELETED in event_types

    @pytest.mark.asyncio
    async def test_cannot_decommission_provisioning_resource(self, orchestrator):
        """Cannot decommission a resource that's still being provisioned."""
        resource = _make_dev_database()
        # Manually set to a state where decommission isn't valid
        resource.status = ResourceStatus.PROVISIONING

        result = await orchestrator.decommission(resource)
        assert not result.success


class TestFullLifecycle:
    """Test the complete lifecycle from creation to deletion."""

    @pytest.mark.asyncio
    async def test_complete_lifecycle(self, orchestrator, event_bus):
        """Full lifecycle: submit → approve → provision → decommission."""
        # 1. Submit
        resource = _make_production_cluster()
        submit = await orchestrator.submit_request(resource, actor="dev-lead")
        assert submit.success
        assert resource.status == ResourceStatus.VALIDATED

        # 2. Approve
        approve = await orchestrator.approve(resource, actor="platform-admin")
        assert approve.success
        assert resource.status == ResourceStatus.APPROVED

        # 3. Provision
        provision = await orchestrator.start_provisioning(resource, actor="ci-pipeline")
        assert provision.success
        assert resource.status == ResourceStatus.READY

        # 4. Decommission
        decom = await orchestrator.decommission(resource, actor="dev-lead")
        assert decom.success
        assert resource.status == ResourceStatus.DELETED

        # Verify full event trail
        events = event_bus.get_events(resource_id=resource.id)
        assert len(events) >= 8  # Multiple events across lifecycle

        # Verify status history
        assert len(resource.status_history) == 7  # All transitions recorded

    @pytest.mark.asyncio
    async def test_lifecycle_with_auto_approval(self, orchestrator):
        """Dev resources skip manual approval — faster path to READY."""
        resource = _make_dev_database()

        # Submit (auto-approves)
        await orchestrator.submit_request(resource)
        assert resource.status == ResourceStatus.APPROVED

        # Provision directly
        result = await orchestrator.start_provisioning(resource)
        assert result.success
        assert resource.status == ResourceStatus.READY

        # Only 5 transitions (skipped manual approval step)
        # REQUESTED→VALIDATED, VALIDATED→APPROVED, APPROVED→PROVISIONING,
        # PROVISIONING→BOOTSTRAPPING, BOOTSTRAPPING→READY
        assert len(resource.status_history) == 5
