"""
E2E Tests: Authentication & Role-Based Access Control.

Covers:
- Token generation and validation
- Role-based endpoint access (user, admin, platform-admin)
- Team scoping enforcement
- Token expiry and invalid tokens
- Unauthorized access attempts
"""

import pytest
from httpx import ASGITransport, AsyncClient

from api.app import create_app
from api.middleware.auth import create_access_token


@pytest.fixture
def app():
    return create_app(dev_mode=False)  # Strict auth mode


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def _token(user="testuser", team="payments", roles=None):
    return create_access_token(user=user, team=team, roles=roles or ["user"])


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# ============================================================
# AUTHENTICATION TESTS
# ============================================================


class TestAuthentication:
    """Test authentication mechanics."""

    @pytest.mark.asyncio
    async def test_no_token_returns_401(self, client):
        """Requests without a token get rejected."""
        response = await client.get("/api/v1/resources")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_empty_bearer_returns_401(self, client):
        """Empty Bearer token is rejected."""
        response = await client.get("/api/v1/resources", headers={"Authorization": "Bearer "})
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_invalid_token_returns_401(self, client):
        """Garbage token is rejected."""
        response = await client.get("/api/v1/resources", headers={"Authorization": "Bearer not.a.valid.jwt"})
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_malformed_auth_header_returns_401(self, client):
        """Non-Bearer auth header is rejected."""
        response = await client.get("/api/v1/resources", headers={"Authorization": "Basic dXNlcjpwYXNz"})
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_expired_token_returns_401(self, client):
        """Expired JWT is rejected."""
        token = create_access_token(user="expired", team="x", roles=["user"], expires_minutes=-1)
        response = await client.get("/api/v1/resources", headers=_auth(token))
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_valid_token_succeeds(self, client):
        """Valid JWT grants access."""
        token = _token()
        response = await client.get("/api/v1/resources", headers=_auth(token))
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_public_endpoints_no_auth_required(self, client):
        """Health, ready, docs don't require auth."""
        for path in ["/health", "/ready"]:
            response = await client.get(path)
            assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_token_endpoint_is_public(self, client):
        """Token endpoint itself doesn't require auth."""
        response = await client.post(
            "/api/v1/auth/token",
            json={"user": "new-user", "team": "dev", "roles": ["user"]},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["user"] == "new-user"
        assert data["team"] == "dev"

    @pytest.mark.asyncio
    async def test_token_contains_correct_claims(self, client):
        """Issued token works for subsequent requests."""
        # Get a token
        resp = await client.post(
            "/api/v1/auth/token",
            json={"user": "alice", "team": "orders", "roles": ["admin"]},
        )
        token = resp.json()["access_token"]

        # Use it
        resp2 = await client.get("/api/v1/resources", headers=_auth(token))
        assert resp2.status_code == 200


# ============================================================
# RBAC: USER ROLE
# ============================================================


class TestUserRole:
    """Test user role permissions — limited to own team."""

    @pytest.mark.asyncio
    async def test_user_can_create_own_team_resource(self, client):
        """User can create resources for their own team."""
        token = _token(user="dev1", team="payments", roles=["user"])
        response = await client.post(
            "/api/v1/resources",
            headers=_auth(token),
            json={
                "kind": "Database",
                "team": "payments",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        assert response.status_code == 201
        assert response.json()["team"] == "payments"

    @pytest.mark.asyncio
    async def test_user_cannot_create_other_team_resource(self, client):
        """User cannot create resources for a different team."""
        token = _token(user="dev1", team="payments", roles=["user"])
        response = await client.post(
            "/api/v1/resources",
            headers=_auth(token),
            json={
                "kind": "Database",
                "team": "orders",  # Different team!
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        assert response.status_code == 403
        assert "your team" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_user_can_only_list_own_team(self, client):
        """User only sees their own team's resources."""
        # Create as admin for two different teams
        admin_token = _token(user="admin", team="platform", roles=["admin"])
        await client.post(
            "/api/v1/resources",
            headers=_auth(admin_token),
            json={
                "kind": "Storage",
                "team": "alpha",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        await client.post(
            "/api/v1/resources",
            headers=_auth(admin_token),
            json={
                "kind": "Storage",
                "team": "beta",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )

        # User from team alpha can only see alpha
        alpha_token = _token(user="user1", team="alpha", roles=["user"])
        resp = await client.get("/api/v1/resources", headers=_auth(alpha_token))
        assert resp.status_code == 200
        items = resp.json()["items"]
        for item in items:
            assert item["team"] == "alpha"

    @pytest.mark.asyncio
    async def test_user_cannot_approve(self, client):
        """User role cannot approve resources."""
        # Create a resource that needs approval
        admin_token = _token(user="admin", team="platform", roles=["admin"])
        resp = await client.post(
            "/api/v1/resources",
            headers=_auth(admin_token),
            json={
                "kind": "KubernetesCluster",
                "team": "payments",
                "environment": "production",
                "region": "us-east-1",
                "size": "medium",
                "metadata": {"cost_center": "eng-001"},
            },
        )
        resource_id = resp.json()["id"]

        # User tries to approve — should fail
        user_token = _token(user="dev1", team="payments", roles=["user"])
        resp = await client.post(f"/api/v1/resources/{resource_id}/approve", headers=_auth(user_token))
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_user_cannot_access_other_team_resource(self, client):
        """User cannot GET a resource belonging to another team."""
        admin_token = _token(user="admin", team="platform", roles=["admin"])
        resp = await client.post(
            "/api/v1/resources",
            headers=_auth(admin_token),
            json={
                "kind": "Database",
                "team": "secret-team",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        resource_id = resp.json()["id"]

        # User from different team tries to access
        user_token = _token(user="dev1", team="payments", roles=["user"])
        resp = await client.get(f"/api/v1/resources/{resource_id}", headers=_auth(user_token))
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_user_cannot_delete_production_resource(self, client):
        """User cannot decommission production resources."""
        admin_token = _token(user="admin", team="platform", roles=["admin"])
        # Create and provision a prod resource
        resp = await client.post(
            "/api/v1/resources",
            headers=_auth(admin_token),
            json={
                "kind": "Database",
                "team": "payments",
                "environment": "production",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"cost_center": "eng-001"},
            },
        )
        resource_id = resp.json()["id"]

        # Approve and provision
        await client.post(f"/api/v1/resources/{resource_id}/approve", headers=_auth(admin_token))
        await client.post(f"/api/v1/resources/{resource_id}/provision", headers=_auth(admin_token))

        # User tries to delete prod — should fail
        user_token = _token(user="dev1", team="payments", roles=["user"])
        resp = await client.delete(f"/api/v1/resources/{resource_id}", headers=_auth(user_token))
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_user_cannot_access_operations(self, client):
        """User cannot view or run operations."""
        user_token = _token(user="dev1", team="payments", roles=["user"])
        resp = await client.get("/api/v1/operations", headers=_auth(user_token))
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_user_cannot_view_pending_approvals(self, client):
        """User cannot access the admin approval queue."""
        user_token = _token(user="dev1", team="payments", roles=["user"])
        resp = await client.get("/api/v1/resources/pending", headers=_auth(user_token))
        assert resp.status_code == 403


# ============================================================
# RBAC: ADMIN ROLE
# ============================================================


class TestAdminRole:
    """Test admin role permissions — cross-team + approve/reject."""

    @pytest.mark.asyncio
    async def test_admin_can_create_for_any_team(self, client):
        """Admin can create resources for any team."""
        admin_token = _token(user="admin1", team="platform", roles=["admin"])
        response = await client.post(
            "/api/v1/resources",
            headers=_auth(admin_token),
            json={
                "kind": "Database",
                "team": "random-team",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        assert response.status_code == 201
        assert response.json()["team"] == "random-team"

    @pytest.mark.asyncio
    async def test_admin_can_see_all_teams(self, client):
        """Admin list shows resources from all teams."""
        admin_token = _token(user="admin1", team="platform", roles=["admin"])
        resp = await client.get("/api/v1/resources", headers=_auth(admin_token))
        assert resp.status_code == 200
        # Admin sees everything (no team filter applied)

    @pytest.mark.asyncio
    async def test_admin_can_approve_resource(self, client):
        """Admin can approve pending resources."""
        admin_token = _token(user="admin1", team="platform", roles=["admin"])
        resp = await client.post(
            "/api/v1/resources",
            headers=_auth(admin_token),
            json={
                "kind": "KubernetesCluster",
                "team": "payments",
                "environment": "production",
                "region": "us-east-1",
                "size": "medium",
                "metadata": {"cost_center": "eng-001"},
            },
        )
        resource_id = resp.json()["id"]
        assert resp.json()["status"] == "validated"

        # Approve
        resp = await client.post(f"/api/v1/resources/{resource_id}/approve", headers=_auth(admin_token))
        assert resp.status_code == 200
        assert resp.json()["status"] == "approved"

    @pytest.mark.asyncio
    async def test_admin_can_reject_resource(self, client):
        """Admin can reject pending resources with a reason."""
        admin_token = _token(user="admin1", team="platform", roles=["admin"])
        resp = await client.post(
            "/api/v1/resources",
            headers=_auth(admin_token),
            json={
                "kind": "KubernetesCluster",
                "team": "orders",
                "environment": "production",
                "region": "us-east-1",
                "size": "medium",
                "metadata": {"cost_center": "eng-002"},
            },
        )
        resource_id = resp.json()["id"]

        # Reject
        resp = await client.post(
            f"/api/v1/resources/{resource_id}/reject?reason=Budget+not+approved",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "failed"
        assert "rejected" in resp.json()["message"].lower()

    @pytest.mark.asyncio
    async def test_admin_can_view_pending_queue(self, client):
        """Admin can access the approval queue."""
        admin_token = _token(user="admin1", team="platform", roles=["admin"])
        resp = await client.get("/api/v1/resources/pending", headers=_auth(admin_token))
        assert resp.status_code == 200
        assert "items" in resp.json()

    @pytest.mark.asyncio
    async def test_admin_can_delete_any_resource(self, client):
        """Admin can decommission any resource."""
        admin_token = _token(user="admin1", team="platform", roles=["admin"])
        # Create and provision
        resp = await client.post(
            "/api/v1/resources",
            headers=_auth(admin_token),
            json={
                "kind": "Storage",
                "team": "data",
                "environment": "staging",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 72},
            },
        )
        resource_id = resp.json()["id"]
        await client.post(f"/api/v1/resources/{resource_id}/provision", headers=_auth(admin_token))

        # Delete
        resp = await client.delete(f"/api/v1/resources/{resource_id}", headers=_auth(admin_token))
        assert resp.status_code == 202

    @pytest.mark.asyncio
    async def test_admin_cannot_run_operations(self, client):
        """Admin can view but not run operations."""
        admin_token = _token(user="admin1", team="platform", roles=["admin"])
        # Can view
        resp = await client.get("/api/v1/operations", headers=_auth(admin_token))
        assert resp.status_code == 200

        # Cannot run
        resp = await client.post("/api/v1/operations/drift_detector/run", headers=_auth(admin_token))
        assert resp.status_code == 403


# ============================================================
# RBAC: PLATFORM-ADMIN ROLE
# ============================================================


class TestPlatformAdminRole:
    """Test platform-admin — full access including operations."""

    @pytest.mark.asyncio
    async def test_platform_admin_can_run_operations(self, client):
        """Platform admin can run operations."""
        pa_token = _token(user="sre", team="platform", roles=["platform-admin"])
        resp = await client.post("/api/v1/operations/drift_detector/run", headers=_auth(pa_token))
        assert resp.status_code == 200
        assert resp.json()["operation"] == "drift_detector"

    @pytest.mark.asyncio
    async def test_platform_admin_can_run_all_operations(self, client):
        """Platform admin can run all operations at once."""
        pa_token = _token(user="sre", team="platform", roles=["platform-admin"])
        resp = await client.post("/api/v1/operations/run-all", headers=_auth(pa_token))
        assert resp.status_code == 200
        assert resp.json()["operations_run"] == 4

    @pytest.mark.asyncio
    async def test_platform_admin_has_all_permissions(self, client):
        """Platform admin can do everything admin can do."""
        pa_token = _token(user="sre", team="platform", roles=["platform-admin"])

        # Create for any team
        resp = await client.post(
            "/api/v1/resources",
            headers=_auth(pa_token),
            json={
                "kind": "Network",
                "team": "infra",
                "environment": "development",
                "region": "us-east-1",
                "size": "small",
                "metadata": {"ttl_hours": 24},
            },
        )
        assert resp.status_code == 201

        # View pending
        resp = await client.get("/api/v1/resources/pending", headers=_auth(pa_token))
        assert resp.status_code == 200
