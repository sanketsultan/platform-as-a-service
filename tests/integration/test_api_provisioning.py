"""
Integration tests for the API provisioning endpoints.

Tests the full HTTP flow through create → approve → provision → delete
using the test client with MockProvisioner.
"""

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


class TestProvisioningAPI:
    """Test the full provisioning flow via HTTP."""

    @pytest.mark.asyncio
    async def test_create_and_provision_dev_resource(self, client):
        """Dev resources auto-approve and can be provisioned immediately."""
        # Create (auto-approves)
        create_payload = {
            "kind": "Database",
            "team": "orders",
            "environment": "development",
            "region": "us-west-2",
            "size": "small",
            "spec": {"engine": "postgresql"},
            "metadata": {"ttl_hours": 48},
        }
        response = await client.post("/api/v1/resources", json=create_payload)
        assert response.status_code == 201
        data = response.json()
        resource_id = data["id"]
        assert data["status"] == "approved"  # Auto-approved for dev

        # Provision
        response = await client.post(f"/api/v1/resources/{resource_id}/provision")
        assert response.status_code == 202
        data = response.json()
        assert data["status"] == "ready"
        assert len(data["bootstrap_results"]) >= 6  # Common + resource-specific steps

    @pytest.mark.asyncio
    async def test_create_production_requires_approval(self, client):
        """Production clusters need manual approval before provisioning."""
        create_payload = {
            "kind": "KubernetesCluster",
            "team": "payments",
            "environment": "production",
            "region": "us-east-1",
            "size": "medium",
            "metadata": {"cost_center": "eng-001"},
        }
        response = await client.post("/api/v1/resources", json=create_payload)
        assert response.status_code == 201
        data = response.json()
        resource_id = data["id"]
        assert data["status"] == "validated"  # Needs approval

        # Try to provision without approval — should fail
        response = await client.post(f"/api/v1/resources/{resource_id}/provision")
        assert response.status_code == 409

        # Approve
        response = await client.post(f"/api/v1/resources/{resource_id}/approve")
        assert response.status_code == 200
        assert response.json()["status"] == "approved"

        # Now provision succeeds
        response = await client.post(f"/api/v1/resources/{resource_id}/provision")
        assert response.status_code == 202
        assert response.json()["status"] == "ready"

    @pytest.mark.asyncio
    async def test_decommission_ready_resource(self, client):
        """Can delete a resource that's in READY state."""
        # Create + provision
        create_payload = {
            "kind": "Storage",
            "team": "data",
            "environment": "staging",
            "region": "us-east-1",
            "size": "small",
            "metadata": {"ttl_hours": 72},
        }
        response = await client.post("/api/v1/resources", json=create_payload)
        resource_id = response.json()["id"]

        # Provision
        await client.post(f"/api/v1/resources/{resource_id}/provision")

        # Delete
        response = await client.delete(f"/api/v1/resources/{resource_id}")
        assert response.status_code == 202
        data = response.json()
        assert data["status"] == "deleted"

    @pytest.mark.asyncio
    async def test_cannot_provision_twice(self, client):
        """Provisioning a READY resource should fail."""
        create_payload = {
            "kind": "Database",
            "team": "analytics",
            "environment": "development",
            "region": "eu-west-1",
            "size": "small",
            "metadata": {"ttl_hours": 24},
        }
        response = await client.post("/api/v1/resources", json=create_payload)
        resource_id = response.json()["id"]

        # First provision
        response = await client.post(f"/api/v1/resources/{resource_id}/provision")
        assert response.status_code == 202

        # Second provision — resource is now READY, not APPROVED
        response = await client.post(f"/api/v1/resources/{resource_id}/provision")
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_events_recorded_through_lifecycle(self, client):
        """Events endpoint shows the full lifecycle history."""
        create_payload = {
            "kind": "Network",
            "team": "infra",
            "environment": "development",
            "region": "us-east-1",
            "size": "small",
            "metadata": {"ttl_hours": 24},
        }
        response = await client.post("/api/v1/resources", json=create_payload)
        resource_id = response.json()["id"]

        # Provision
        await client.post(f"/api/v1/resources/{resource_id}/provision")

        # Check events
        response = await client.get(f"/api/v1/resources/{resource_id}/events")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 5  # Multiple lifecycle events
        event_types = [e["type"] for e in data["events"]]
        assert "resource.requested" in event_types
        assert "resource.ready" in event_types
