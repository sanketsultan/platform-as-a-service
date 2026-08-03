"""
E2E Tests: Full Resource Lifecycle.

Covers positive and negative scenarios for the complete lifecycle:
- Create → Validate → Approve → Provision → Ready → Decommission → Deleted
- Validation failures (bad region, missing fields, oversized dev)
- Well-Architected enforcement (cost pillar blocks oversized dev)
- State machine guards (can't provision without approve, etc.)
- Event trail verification
- Compliance checks
"""

import pytest
from httpx import ASGITransport, AsyncClient

from api.app import create_app
from api.middleware.auth import create_access_token


@pytest.fixture
def app():
    return create_app(dev_mode=False)


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def _admin_token():
    return create_access_token(user="admin", team="platform", roles=["admin"])


def _user_token(team="payments"):
    return create_access_token(user="dev", team=team, roles=["user"])


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# ============================================================
# POSITIVE: HAPPY PATH LIFECYCLE
# ============================================================


class TestHappyPathLifecycle:
    """Complete lifecycle from creation to deletion — everything works."""

    @pytest.mark.asyncio
    async def test_dev_database_full_lifecycle(self, client):
        """Dev database: create → auto-approve → provision → ready → delete."""
        token = _admin_token()
        h = _auth(token)

        # Create
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "orders",
                "environment": "development",
                "region": "us-west-2",
                "size": "small",
                "spec": {"engine": "postgresql", "version": "15"},
                "metadata": {"ttl_hours": 48},
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        rid = data["id"]
        assert data["status"] == "approved"  # Auto-approved for dev
        assert data["well_architected"]["security"] == "enforced"

        # Provision
        resp = await client.post(f"/api/v1/resources/{rid}/provision", headers=h)
        assert resp.status_code == 202
        data = resp.json()
        assert data["status"] == "ready"
        assert len(data["bootstrap_results"]) >= 6

        # Verify all bootstrap steps succeeded
        for step in data["bootstrap_results"]:
            assert step["success"], f"Bootstrap step '{step['step']}' failed"

        # Check compliance
        resp = await client.get(f"/api/v1/resources/{rid}/compliance", headers=h)
        assert resp.status_code == 200
        assert resp.json()["overall_status"] == "compliant"

        # Check events
        resp = await client.get(f"/api/v1/resources/{rid}/events", headers=h)
        assert resp.status_code == 200
        events = resp.json()["events"]
        types = [e["type"] for e in events]
        assert "resource.requested" in types
        assert "resource.ready" in types

        # Decommission
        resp = await client.delete(f"/api/v1/resources/{rid}", headers=h)
        assert resp.status_code == 202
        assert resp.json()["status"] == "deleted"

    @pytest.mark.asyncio
    async def test_production_cluster_with_approval(self, client):
        """Prod cluster: create → validated → approve → provision → ready."""
        token = _admin_token()
        h = _auth(token)

        # Create (needs approval)
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "KubernetesCluster",
                "team": "payments",
                "environment": "production",
                "region": "us-east-1",
                "size": "medium",
                "spec": {"kubernetes_version": "1.29"},
                "metadata": {"cost_center": "eng-001", "project": "payments-v2"},
            },
        )
        assert resp.status_code == 201
        rid = resp.json()["id"]
        assert resp.json()["status"] == "validated"

        # Cannot provision without approval
        resp = await client.post(f"/api/v1/resources/{rid}/provision", headers=h)
        assert resp.status_code == 409

        # Approve
        resp = await client.post(f"/api/v1/resources/{rid}/approve", headers=h)
        assert resp.status_code == 200
        assert resp.json()["status"] == "approved"

        # Provision
        resp = await client.post(f"/api/v1/resources/{rid}/provision", headers=h)
        assert resp.status_code == 202
        assert resp.json()["status"] == "ready"


# ============================================================
# NEGATIVE: VALIDATION FAILURES
# ============================================================


class TestValidationFailures:
    """Test that invalid requests are properly rejected."""

    @pytest.mark.asyncio
    async def test_invalid_region_rejected(self, client):
        """Unsupported region is rejected with 422."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "payments",
                "environment": "development",
                "region": "mars-central-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_empty_team_rejected(self, client):
        """Team name too short is rejected."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "x",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_production_without_cost_center_rejected(self, client):
        """Production resources require cost_center."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "payments",
                "environment": "production",
                "region": "us-east-1",
                "size": "small",
                "metadata": {},
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_oversized_dev_resource_blocked_by_wa(self, client):
        """Large dev resources blocked by cost optimization pillar."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "KubernetesCluster",
                "team": "test-team",
                "environment": "development",
                "region": "us-east-1",
                "size": "large",
                "metadata": {"ttl_hours": 24},
            },
        )
        assert resp.status_code == 422
        detail = resp.json()["detail"]
        assert "well_architected" in str(detail).lower() or "cost" in str(detail).lower()

    @pytest.mark.asyncio
    async def test_invalid_kind_rejected(self, client):
        """Invalid resource kind is rejected by Pydantic."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "InvalidThing",
                "team": "payments",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_invalid_environment_rejected(self, client):
        """Invalid environment value is rejected."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "payments",
                "environment": "sandbox",
                "region": "us-east-1",
                "size": "small",
                "metadata": {},
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_missing_required_fields_rejected(self, client):
        """Missing kind/team/environment is rejected."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "size": "small",
                "region": "us-east-1",
            },
        )
        assert resp.status_code == 422


# ============================================================
# NEGATIVE: STATE MACHINE VIOLATIONS
# ============================================================


class TestStateMachineViolations:
    """Test that invalid state transitions are blocked."""

    @pytest.mark.asyncio
    async def test_cannot_provision_without_approval(self, client):
        """Resource in validated state can't be provisioned directly."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "KubernetesCluster",
                "team": "payments",
                "environment": "production",
                "region": "us-east-1",
                "size": "medium",
                "metadata": {"cost_center": "eng-001"},
            },
        )
        rid = resp.json()["id"]
        assert resp.json()["status"] == "validated"

        resp = await client.post(f"/api/v1/resources/{rid}/provision", headers=h)
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_cannot_approve_already_approved(self, client):
        """Can't approve a resource that's already approved."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "orders",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        rid = resp.json()["id"]
        assert resp.json()["status"] == "approved"  # Auto-approved

        resp = await client.post(f"/api/v1/resources/{rid}/approve", headers=h)
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_cannot_provision_twice(self, client):
        """Can't provision a resource that's already ready."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Storage",
                "team": "data",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        rid = resp.json()["id"]
        await client.post(f"/api/v1/resources/{rid}/provision", headers=h)

        resp = await client.post(f"/api/v1/resources/{rid}/provision", headers=h)
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_cannot_delete_validated_resource(self, client):
        """Can't decommission a resource that isn't ready or failed."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "KubernetesCluster",
                "team": "deltest",
                "environment": "production",
                "region": "us-east-1",
                "size": "medium",
                "metadata": {"cost_center": "eng-099"},
            },
        )
        assert resp.status_code == 201, f"Create failed: {resp.json()}"
        rid = resp.json()["id"]
        assert resp.json()["status"] == "validated"

        resp = await client.delete(f"/api/v1/resources/{rid}", headers=h)
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_cannot_delete_already_deleted(self, client):
        """Can't delete a resource that's already deleted."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "cleanup",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        rid = resp.json()["id"]
        await client.post(f"/api/v1/resources/{rid}/provision", headers=h)
        await client.delete(f"/api/v1/resources/{rid}", headers=h)

        resp = await client.delete(f"/api/v1/resources/{rid}", headers=h)
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_reject_non_validated_resource_fails(self, client):
        """Can only reject resources in validated state."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "orders",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        rid = resp.json()["id"]
        # Already approved (dev auto-approve)

        resp = await client.post(f"/api/v1/resources/{rid}/reject?reason=testing", headers=h)
        assert resp.status_code == 409


# ============================================================
# NEGATIVE: NOT FOUND
# ============================================================


class TestNotFound:
    """Test 404 handling for nonexistent resources."""

    @pytest.mark.asyncio
    async def test_get_nonexistent_resource(self, client):
        h = _auth(_admin_token())
        resp = await client.get("/api/v1/resources/res-doesnotexist", headers=h)
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_approve_nonexistent_resource(self, client):
        h = _auth(_admin_token())
        resp = await client.post("/api/v1/resources/res-fake123/approve", headers=h)
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_provision_nonexistent_resource(self, client):
        h = _auth(_admin_token())
        resp = await client.post("/api/v1/resources/res-fake123/provision", headers=h)
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_nonexistent_resource(self, client):
        h = _auth(_admin_token())
        resp = await client.delete("/api/v1/resources/res-fake123", headers=h)
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_compliance_nonexistent_resource(self, client):
        h = _auth(_admin_token())
        resp = await client.get("/api/v1/resources/res-fake123/compliance", headers=h)
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_events_nonexistent_resource(self, client):
        h = _auth(_admin_token())
        resp = await client.get("/api/v1/resources/res-fake123/events", headers=h)
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_run_nonexistent_operation(self, client):
        h = _auth(create_access_token(user="sre", team="p", roles=["platform-admin"]))
        resp = await client.post("/api/v1/operations/nonexistent_op/run", headers=h)
        assert resp.status_code == 404


# ============================================================
# SECURITY: INJECTION & EDGE CASES
# ============================================================


class TestSecurityEdgeCases:
    """Test for injection attacks and malformed inputs."""

    @pytest.mark.asyncio
    async def test_xss_in_team_name(self, client):
        """Script tags in team name don't execute (treated as plain text)."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "<script>alert(1)</script>",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        # Should fail validation (team name too long or invalid)
        assert resp.status_code in (201, 422)
        if resp.status_code == 201:
            # If accepted, verify it's stored as literal text not executed
            rid = resp.json()["id"]
            get_resp = await client.get(f"/api/v1/resources/{rid}", headers=h)
            assert "<script>" in get_resp.json()["team"]

    @pytest.mark.asyncio
    async def test_sql_injection_in_team_name(self, client):
        """SQL injection in team name is treated as plain text."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "'; DROP TABLE resources; --",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        # Pydantic accepts it as string, validation may pass or fail on length
        assert resp.status_code in (201, 422)

    @pytest.mark.asyncio
    async def test_very_long_team_name_rejected(self, client):
        """Team names over 64 chars are rejected."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "a" * 100,
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_negative_ttl_handled(self, client):
        """Negative TTL doesn't crash the system."""
        h = _auth(_admin_token())
        resp = await client.post(
            "/api/v1/resources",
            headers=h,
            json={
                "kind": "Database",
                "team": "payments",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": -1},
            },
        )
        # May succeed or fail validation/quota — should NOT be a 500
        assert resp.status_code in (201, 422, 429)

    @pytest.mark.asyncio
    async def test_huge_page_size_clamped(self, client):
        """Page size over 100 is rejected by query validation."""
        h = _auth(_admin_token())
        resp = await client.get("/api/v1/resources?page_size=9999", headers=h)
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_request_id_header_always_present(self, client):
        """Every response includes X-Request-ID for tracing."""
        h = _auth(_admin_token())
        resp = await client.get("/api/v1/resources", headers=h)
        assert "X-Request-ID" in resp.headers

    @pytest.mark.asyncio
    async def test_rate_limit_headers_present(self, client):
        """Rate limit headers are included in responses."""
        h = _auth(_admin_token())
        resp = await client.get("/api/v1/resources", headers=h)
        assert "X-RateLimit-Limit" in resp.headers
        assert "X-RateLimit-Remaining" in resp.headers
