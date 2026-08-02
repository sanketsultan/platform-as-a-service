"""
Operations layer — ongoing automated management of provisioned resources.

Handles Day-2+ concerns:
- Drift detection (configuration drift from desired state)
- TTL enforcement (auto-decommission expired non-prod resources)
- Compliance scanning (continuous Well-Architected checks)
- Cost optimization (right-sizing, idle detection)
- Auto-upgrades (patch versions, security fixes)
"""

from operations.base import Operation, OperationResult, OperationSchedule, OperationsRunner
from operations.compliance_scanner import ComplianceScanner
from operations.cost_optimizer import CostOptimizer
from operations.drift_detector import DriftDetector
from operations.ttl_enforcer import TTLEnforcer

__all__ = [
    "ComplianceScanner",
    "CostOptimizer",
    "DriftDetector",
    "Operation",
    "OperationResult",
    "OperationSchedule",
    "OperationsRunner",
    "TTLEnforcer",
]


def create_default_runner() -> OperationsRunner:
    """Create an operations runner with all standard operations."""
    runner = OperationsRunner()
    runner.register(DriftDetector())
    runner.register(TTLEnforcer())
    runner.register(ComplianceScanner())
    runner.register(CostOptimizer())
    return runner
