"""Smoke test — verify all core systems import and work together."""

from core.models import (
    Environment,
    KubernetesCluster,
    ResourceKind,
    ResourceSize,
    ResourceStatus,
)
from core.state_machine import ResourceStateMachine
from provisioners import create_default_registry
from well_architected import validate_well_architected


def main():
    # Create a cluster
    cluster = KubernetesCluster.create(
        team="payments",
        environment=Environment.PRODUCTION,
        region="us-east-1",
        size=ResourceSize.MEDIUM,
    )
    print(f"✓ Created: {cluster.id} ({cluster.kind})")

    # Validate Well-Architected
    result = validate_well_architected(cluster)
    print(f"✓ Well-Architected: {result.overall_status} ({result.total_checks_passed}/{result.total_checks} checks)")

    # State machine
    ResourceStateMachine.transition(cluster, ResourceStatus.VALIDATED)
    ResourceStateMachine.transition(cluster, ResourceStatus.APPROVED)
    ResourceStateMachine.transition(cluster, ResourceStatus.PROVISIONING)
    print(f"✓ State machine: {cluster.status} (history: {len(cluster.status_history)} transitions)")

    # Provisioner registry
    registry = create_default_registry()
    provisioner = registry.get_provisioner(ResourceKind.KUBERNETES_CLUSTER)
    print(f"✓ Provisioner: {provisioner.provisioner_type}")

    print("\n✓ All core systems working correctly!")


if __name__ == "__main__":
    main()
