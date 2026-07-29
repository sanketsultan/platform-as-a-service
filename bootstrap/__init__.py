"""Post-provision bootstrap operations."""

from bootstrap.base import BootstrapStep, BootstrapStepResult, ResourceBootstrapper
from bootstrap.cost_controls import CostControlSetup
from bootstrap.database import (
    ApplicationUserSetup,
    BackupVerificationSetup,
    ConnectionPoolerSetup,
    PerformanceInsightsSetup,
    SecretsRotationSetup,
)
from bootstrap.gitops import GitOpsSetup
from bootstrap.network_policies import NetworkPolicySetup
from bootstrap.observability import ObservabilitySetup
from bootstrap.rbac import RBACSetup
from bootstrap.security_agents import SecurityAgentSetup

__all__ = [
    "ApplicationUserSetup",
    "BackupVerificationSetup",
    "BootstrapStep",
    "BootstrapStepResult",
    "ConnectionPoolerSetup",
    "CostControlSetup",
    "GitOpsSetup",
    "NetworkPolicySetup",
    "ObservabilitySetup",
    "PerformanceInsightsSetup",
    "RBACSetup",
    "ResourceBootstrapper",
    "SecretsRotationSetup",
    "SecurityAgentSetup",
]


def create_default_bootstrapper() -> ResourceBootstrapper:
    """
    Create a bootstrapper with the standard step sequence.

    Order matters:
    1. RBAC (team needs access first)
    2. Network policies (secure before anything else runs)
    3. Observability (need visibility into everything after)
    4. Security agents (runtime protection)
    5. Cost controls (governance)
    6. GitOps (deployment pipeline)
    7. Database-specific: connection pooler, secrets rotation, perf insights, app users, backup verify
    """
    bootstrapper = ResourceBootstrapper(
        steps=[
            # Common steps (run for all resource types)
            RBACSetup(),
            NetworkPolicySetup(),
            ObservabilitySetup(),
            SecurityAgentSetup(),
            CostControlSetup(),
            GitOpsSetup(),
            # Database-specific steps (self-skip if resource isn't a database)
            ConnectionPoolerSetup(),
            SecretsRotationSetup(),
            PerformanceInsightsSetup(),
            ApplicationUserSetup(),
            BackupVerificationSetup(),
        ]
    )
    return bootstrapper
