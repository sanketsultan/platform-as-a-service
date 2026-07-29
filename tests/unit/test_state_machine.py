"""Unit tests for the resource state machine."""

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
from core.state_machine import (
    InvalidTransitionError,
    ResourceStateMachine,
)


def _make_resource(status: ResourceStatus = ResourceStatus.REQUESTED) -> Resource:
    """Create a test resource with the given status."""
    resource = Resource(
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
            ),
        ),
    )
    resource.status = status
    return resource


class TestStateMachineTransitions:
    """Test valid and invalid state transitions."""

    def test_requested_to_validated(self):
        resource = _make_resource(ResourceStatus.REQUESTED)
        result = ResourceStateMachine.transition(resource, ResourceStatus.VALIDATED)
        assert result.success
        assert resource.status == ResourceStatus.VALIDATED
        assert result.previous_status == ResourceStatus.REQUESTED
        assert result.new_status == ResourceStatus.VALIDATED

    def test_validated_to_approved(self):
        resource = _make_resource(ResourceStatus.VALIDATED)
        result = ResourceStateMachine.transition(resource, ResourceStatus.APPROVED)
        assert result.success
        assert resource.status == ResourceStatus.APPROVED

    def test_approved_to_provisioning(self):
        resource = _make_resource(ResourceStatus.APPROVED)
        result = ResourceStateMachine.transition(resource, ResourceStatus.PROVISIONING)
        assert result.success
        assert resource.status == ResourceStatus.PROVISIONING

    def test_provisioning_to_bootstrapping(self):
        resource = _make_resource(ResourceStatus.PROVISIONING)
        result = ResourceStateMachine.transition(resource, ResourceStatus.BOOTSTRAPPING)
        assert result.success
        assert resource.status == ResourceStatus.BOOTSTRAPPING

    def test_bootstrapping_to_ready(self):
        resource = _make_resource(ResourceStatus.BOOTSTRAPPING)
        result = ResourceStateMachine.transition(resource, ResourceStatus.READY)
        assert result.success
        assert resource.status == ResourceStatus.READY
        assert resource.ready_at is not None

    def test_ready_to_updating(self):
        resource = _make_resource(ResourceStatus.READY)
        result = ResourceStateMachine.transition(resource, ResourceStatus.UPDATING)
        assert result.success
        assert resource.status == ResourceStatus.UPDATING

    def test_ready_to_decommissioning(self):
        resource = _make_resource(ResourceStatus.READY)
        result = ResourceStateMachine.transition(resource, ResourceStatus.DECOMMISSIONING)
        assert result.success
        assert resource.status == ResourceStatus.DECOMMISSIONING

    def test_decommissioning_to_deleted(self):
        resource = _make_resource(ResourceStatus.DECOMMISSIONING)
        result = ResourceStateMachine.transition(resource, ResourceStatus.DELETED)
        assert result.success
        assert resource.status == ResourceStatus.DELETED
        assert resource.deleted_at is not None

    def test_invalid_transition_raises_error(self):
        resource = _make_resource(ResourceStatus.REQUESTED)
        with pytest.raises(InvalidTransitionError) as exc_info:
            ResourceStateMachine.transition(resource, ResourceStatus.READY)
        assert "cannot move from" in str(exc_info.value)

    def test_cannot_transition_from_deleted(self):
        resource = _make_resource(ResourceStatus.DELETED)
        with pytest.raises(InvalidTransitionError):
            ResourceStateMachine.transition(resource, ResourceStatus.REQUESTED)

    def test_any_state_can_fail(self):
        for status in [
            ResourceStatus.REQUESTED,
            ResourceStatus.VALIDATED,
            ResourceStatus.APPROVED,
            ResourceStatus.PROVISIONING,
            ResourceStatus.BOOTSTRAPPING,
            ResourceStatus.UPDATING,
        ]:
            resource = _make_resource(status)
            result = ResourceStateMachine.fail(resource, "Something went wrong")
            assert result.success
            assert resource.status == ResourceStatus.FAILED


class TestStateMachineHelpers:
    """Test helper methods."""

    def test_can_transition_returns_true_for_valid(self):
        resource = _make_resource(ResourceStatus.REQUESTED)
        assert ResourceStateMachine.can_transition(resource, ResourceStatus.VALIDATED)

    def test_can_transition_returns_false_for_invalid(self):
        resource = _make_resource(ResourceStatus.REQUESTED)
        assert not ResourceStateMachine.can_transition(resource, ResourceStatus.READY)

    def test_get_valid_transitions(self):
        resource = _make_resource(ResourceStatus.READY)
        valid = ResourceStateMachine.get_valid_transitions(resource)
        assert ResourceStatus.UPDATING in valid
        assert ResourceStatus.DECOMMISSIONING in valid
        assert ResourceStatus.PROVISIONING not in valid

    def test_retry_from_failed(self):
        resource = _make_resource(ResourceStatus.FAILED)
        result = ResourceStateMachine.retry(resource)
        assert result.success
        assert resource.status == ResourceStatus.REQUESTED

    def test_retry_from_non_failed_raises(self):
        resource = _make_resource(ResourceStatus.READY)
        with pytest.raises(InvalidTransitionError):
            ResourceStateMachine.retry(resource)

    def test_decommission_from_ready(self):
        resource = _make_resource(ResourceStatus.READY)
        result = ResourceStateMachine.decommission(resource, reason="TTL expired")
        assert result.success
        assert resource.status == ResourceStatus.DECOMMISSIONING

    def test_transition_records_history(self):
        resource = _make_resource(ResourceStatus.REQUESTED)
        ResourceStateMachine.transition(resource, ResourceStatus.VALIDATED)
        ResourceStateMachine.transition(resource, ResourceStatus.APPROVED)
        assert len(resource.status_history) == 2
        assert resource.status_history[0]["from"] == ResourceStatus.REQUESTED
        assert resource.status_history[0]["to"] == ResourceStatus.VALIDATED

    def test_transition_result_has_metadata(self):
        resource = _make_resource(ResourceStatus.REQUESTED)
        result = ResourceStateMachine.transition(
            resource, ResourceStatus.VALIDATED, reason="All checks passed", actor="ci-bot"
        )
        assert result.metadata["reason"] == "All checks passed"
        assert result.metadata["actor"] == "ci-bot"
        assert result.metadata["team"] == "payments"
