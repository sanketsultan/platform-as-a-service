"""Unit tests for the API layer."""

import pytest
from httpx import ASGITransport, AsyncClient

from api.app import create_app


@pytest.fixture
def app():
    """Create a test app instance."""
    return create_app(dev_mode=True)


@pytest.fixture
async def client(app):
    """Create an async test client."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


class TestHealthEndpoints:
    """Test health check endpoints."""

    @pytest.mark.asyncio
    async def test_health(self, client):
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"

    @pytest.mark.asyncio
    async def test_ready(self, client):
        response = await client.get("/ready")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ready"


class TestResourceEndpoints:
    """Test resource CRUD endpoints."""

    @pytest.mark.asyncio
    async def test_create_resource_success(self, client):
        payload = {
            "kind": "KubernetesCluster",
            "team": "payments",
            "environment": "production",
            "region": "us-east-1",
            "size": "medium",
            "spec": {"kubernetes_version": "1.29"},
            "metadata": {"cost_center": "eng-001", "project": "payments-v2"},
        }
        response = await client.post("/api/v1/resources", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert data["kind"] == "KubernetesCluster"
        assert data["team"] == "payments"
        assert data["status"] == "validated"
        assert data["well_architected"]["security"] == "enforced"
        assert "id" in data
        assert data["links"] is not None

    @pytest.mark.asyncio
    async def test_create_resource_invalid_region(self, client):
        payload = {
            "kind": "Database",
            "team": "payments",
            "environment": "production",
            "region": "invalid-region-99",
            "size": "medium",
            "metadata": {"cost_center": "eng-001"},
        }
        response = await client.post("/api/v1/resources", json=payload)
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_resource_missing_cost_center_prod(self, client):
        payload = {
            "kind": "Database",
            "team": "payments",
            "environment": "production",
            "region": "us-east-1",
            "size": "medium",
            "metadata": {},  # No cost center for production
        }
        response = await client.post("/api/v1/resources", json=payload)
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_list_resources_empty(self, client):
        response = await client.get("/api/v1/resources")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 0
        assert "items" in data

    @pytest.mark.asyncio
    async def test_get_resource_not_found(self, client):
        response = await client.get("/api/v1/resources/nonexistent-id")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_create_and_get_resource(self, client):
        # Create
        payload = {
            "kind": "Database",
            "team": "orders",
            "environment": "staging",
            "region": "us-west-2",
            "size": "small",
            "spec": {"engine": "postgresql", "version": "15"},
            "metadata": {"ttl_hours": 48},
        }
        create_response = await client.post("/api/v1/resources", json=payload)
        assert create_response.status_code == 201
        resource_id = create_response.json()["id"]

        # Get
        get_response = await client.get(f"/api/v1/resources/{resource_id}")
        assert get_response.status_code == 200
        data = get_response.json()
        assert data["id"] == resource_id
        assert data["team"] == "orders"

    @pytest.mark.asyncio
    async def test_create_and_get_compliance(self, client):
        # Create a resource first
        payload = {
            "kind": "KubernetesCluster",
            "team": "platform",
            "environment": "production",
            "region": "eu-west-1",
            "size": "medium",
            "metadata": {"cost_center": "platform-001"},
        }
        create_response = await client.post("/api/v1/resources", json=payload)
        resource_id = create_response.json()["id"]

        # Get compliance
        response = await client.get(f"/api/v1/resources/{resource_id}/compliance")
        assert response.status_code == 200
        data = response.json()
        assert data["resource_id"] == resource_id
        assert data["overall_status"] == "compliant"
        assert "security" in data["pillars"]
        assert "reliability" in data["pillars"]

    @pytest.mark.asyncio
    async def test_delete_resource_not_ready_returns_error(self, client):
        # Create a resource (starts in VALIDATED state after creation)
        payload = {
            "kind": "Storage",
            "team": "data",
            "environment": "development",
            "region": "us-east-1",
            "size": "small",
            "metadata": {"ttl_hours": 24},
        }
        create_response = await client.post("/api/v1/resources", json=payload)
        resource_id = create_response.json()["id"]

        # Try to delete — should fail because resource is in VALIDATED state,
        # not READY (decommission only valid from READY or FAILED)
        response = await client.delete(f"/api/v1/resources/{resource_id}")
        assert response.status_code == 409


class TestRequestHeaders:
    """Test middleware behavior."""

    @pytest.mark.asyncio
    async def test_request_id_header_returned(self, client):
        response = await client.get("/health")
        assert "X-Request-ID" in response.headers

    @pytest.mark.asyncio
    async def test_custom_request_id_preserved(self, client):
        custom_id = "my-custom-request-id-123"
        response = await client.get("/health", headers={"X-Request-ID": custom_id})
        assert response.headers["X-Request-ID"] == custom_id

    @pytest.mark.asyncio
    async def test_rate_limit_headers(self, client):
        response = await client.get("/api/v1/resources")
        assert "X-RateLimit-Limit" in response.headers
        assert "X-RateLimit-Remaining" in response.headers
