"""Unit tests for the Well-Architected policy engine."""

from core.models.base import (
    CostTags,
    Environment,
    Resource,
    ResourceKind,
    ResourceMetadata,
    ResourceSize,
)
from well_architected.types import PillarName
from well_architected.validator import validate_single_pillar, validate_well_architected


def _make_resource(
    kind: ResourceKind = ResourceKind.KUBERNETES_CLUSTER,
    environment: Environment = Environment.PRODUCTION,
    size: ResourceSize = ResourceSize.MEDIUM,
    region: str = "us-east-1",
    team: str = "payments",
    ttl_hours: int | None = None,
) -> Resource:
    """Create a test resource."""
    return Resource(
        kind=kind,
        team=team,
        environment=environment,
        region=region,
        size=size,
        metadata=ResourceMetadata(
            created_by="test-user",
            cost_tags=CostTags(
                team=team,
                environment=environment,
                cost_center="eng-001",
            ),
            ttl_hours=ttl_hours,
        ),
    )


class TestUnifiedValidator:
    """Test the unified Well-Architected validator."""

    def test_production_cluster_passes_all_pillars(self):
        resource = _make_resource()
        result = validate_well_architected(resource)
        assert result.overall_status == "compliant"
        assert result.total_checks_passed == result.total_checks
        assert len(result.pillars) == 6

    def test_all_six_pillars_evaluated(self):
        resource = _make_resource()
        result = validate_well_architected(resource)
        expected_pillars = {
            PillarName.SECURITY,
            PillarName.RELIABILITY,
            PillarName.COST_OPTIMIZATION,
            PillarName.PERFORMANCE,
            PillarName.OPERATIONAL_EXCELLENCE,
            PillarName.SUSTAINABILITY,
        }
        assert set(result.pillars.keys()) == expected_pillars

    def test_database_resource_passes(self):
        resource = _make_resource(kind=ResourceKind.DATABASE)
        result = validate_well_architected(resource)
        assert result.overall_status == "compliant"

    def test_network_resource_passes(self):
        resource = _make_resource(kind=ResourceKind.NETWORK)
        result = validate_well_architected(resource)
        assert result.overall_status == "compliant"

    def test_storage_resource_passes(self):
        resource = _make_resource(kind=ResourceKind.STORAGE)
        result = validate_well_architected(resource)
        assert result.overall_status == "compliant"

    def test_dev_large_resource_fails_cost_pillar(self):
        resource = _make_resource(
            environment=Environment.DEVELOPMENT,
            size=ResourceSize.LARGE,
        )
        result = validate_well_architected(resource)
        # Cost optimization should flag oversized dev resources
        cost_result = result.pillars[PillarName.COST_OPTIMIZATION]
        assert cost_result.status == "non_compliant"

    def test_enforced_defaults_collected(self):
        resource = _make_resource()
        result = validate_well_architected(resource)
        assert "encryption_at_rest" in result.enforced_defaults
        assert "multi_az" in result.enforced_defaults
        assert "observability" in result.enforced_defaults


class TestSecurityPillar:
    """Test security pillar validation."""

    def test_security_passes_for_standard_resource(self):
        resource = _make_resource()
        result = validate_single_pillar(resource, PillarName.SECURITY)
        assert result.is_compliant
        assert result.checks_passed == result.checks_total

    def test_security_checks_encryption(self):
        resource = _make_resource()
        result = validate_single_pillar(resource, PillarName.SECURITY)
        check_names = [c.name for c in result.checks]
        assert "encryption_at_rest" in check_names
        assert "encryption_in_transit" in check_names


class TestReliabilityPillar:
    """Test reliability pillar validation."""

    def test_production_gets_disaster_recovery_check(self):
        resource = _make_resource(environment=Environment.PRODUCTION)
        result = validate_single_pillar(resource, PillarName.RELIABILITY)
        check_names = [c.name for c in result.checks]
        assert "disaster_recovery" in check_names

    def test_non_production_skips_disaster_recovery(self):
        resource = _make_resource(environment=Environment.DEVELOPMENT)
        result = validate_single_pillar(resource, PillarName.RELIABILITY)
        check_names = [c.name for c in result.checks]
        assert "disaster_recovery" not in check_names


class TestCostOptimizationPillar:
    """Test cost optimization pillar validation."""

    def test_missing_tags_fails(self):
        resource = Resource(
            kind=ResourceKind.KUBERNETES_CLUSTER,
            team="",
            environment=Environment.PRODUCTION,
            region="us-east-1",
            size=ResourceSize.MEDIUM,
            metadata=ResourceMetadata(
                created_by="test-user",
                cost_tags=CostTags(team="", environment="production"),
            ),
        )
        result = validate_single_pillar(resource, PillarName.COST_OPTIMIZATION)
        tagging_check = next(c for c in result.checks if c.name == "mandatory_tagging")
        assert not tagging_check.passed

    def test_excessive_ttl_non_prod_fails(self):
        resource = _make_resource(
            environment=Environment.DEVELOPMENT,
            ttl_hours=1000,  # Over 720 limit
        )
        result = validate_single_pillar(resource, PillarName.COST_OPTIMIZATION)
        ttl_check = next(c for c in result.checks if c.name == "ttl_enforcement")
        assert not ttl_check.passed


class TestSustainabilityPillar:
    """Test sustainability pillar validation."""

    def test_low_carbon_region_noted(self):
        resource = _make_resource(region="eu-west-1")
        result = validate_single_pillar(resource, PillarName.SUSTAINABILITY)
        region_check = next(c for c in result.checks if c.name == "carbon_aware_region")
        assert region_check.passed
        assert "high renewable" in region_check.message

    def test_non_prod_gets_scale_to_zero(self):
        resource = _make_resource(environment=Environment.DEVELOPMENT)
        result = validate_single_pillar(resource, PillarName.SUSTAINABILITY)
        check_names = [c.name for c in result.checks]
        assert "scale_to_zero" in check_names
