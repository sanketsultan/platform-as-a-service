"""Shared types for the Well-Architected policy engine."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class PillarName(StrEnum):
    """The six AWS Well-Architected pillars."""

    SECURITY = "security"
    RELIABILITY = "reliability"
    COST_OPTIMIZATION = "cost_optimization"
    PERFORMANCE = "performance"
    OPERATIONAL_EXCELLENCE = "operational_excellence"
    SUSTAINABILITY = "sustainability"


class PillarCheck(BaseModel):
    """A single compliance check within a pillar."""

    name: str
    passed: bool
    message: str
    enforced: bool = True  # Platform enforces this (not just advisory)
    severity: str = "high"  # high | medium | low
    remediation: str | None = None  # How to fix if failed


class PillarResult(BaseModel):
    """Result of validating a resource against one pillar."""

    pillar: PillarName
    status: str  # compliant | non_compliant | warning
    checks_passed: int
    checks_total: int
    checks: list[PillarCheck] = Field(default_factory=list)
    findings: list[dict[str, Any]] = Field(default_factory=list)
    enforced_defaults: dict[str, Any] = Field(default_factory=dict)

    @property
    def is_compliant(self) -> bool:
        return self.status == "compliant"


class WellArchitectedResult(BaseModel):
    """Combined result of all six pillar validations."""

    overall_status: str  # compliant | non_compliant | warning
    pillars: dict[PillarName, PillarResult] = Field(default_factory=dict)
    total_checks_passed: int = 0
    total_checks: int = 0
    enforced_defaults: dict[str, Any] = Field(default_factory=dict)

    @property
    def is_compliant(self) -> bool:
        return self.overall_status == "compliant"

    @property
    def non_compliant_pillars(self) -> list[PillarName]:
        return [name for name, result in self.pillars.items() if not result.is_compliant]
