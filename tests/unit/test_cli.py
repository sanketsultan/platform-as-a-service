"""Unit tests for the CLI commands."""

import pytest
from click.testing import CliRunner

from cli.main import cli


@pytest.fixture
def runner():
    """CLI test runner."""
    return CliRunner()


class TestCLIHelp:
    """Test that CLI commands render help correctly."""

    def test_main_help(self, runner):
        result = runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "Platform CLI" in result.output
        assert "create" in result.output
        assert "approve" in result.output
        assert "provision" in result.output

    def test_create_help(self, runner):
        result = runner.invoke(cli, ["create", "--help"])
        assert result.exit_code == 0
        assert "cluster" in result.output
        assert "database" in result.output

    def test_create_cluster_help(self, runner):
        result = runner.invoke(cli, ["create", "cluster", "--help"])
        assert result.exit_code == 0
        assert "--team" in result.output
        assert "--env" in result.output
        assert "--size" in result.output
        assert "--region" in result.output
        assert "--k8s-version" in result.output

    def test_create_database_help(self, runner):
        result = runner.invoke(cli, ["create", "database", "--help"])
        assert result.exit_code == 0
        assert "--team" in result.output
        assert "--engine" in result.output
        assert "postgresql" in result.output
        assert "mysql" in result.output

    def test_compliance_help(self, runner):
        result = runner.invoke(cli, ["compliance", "--help"])
        assert result.exit_code == 0
        assert "RESOURCE_ID" in result.output

    def test_login_help(self, runner):
        result = runner.invoke(cli, ["login", "--help"])
        assert result.exit_code == 0
        assert "--user" in result.output
        assert "--team" in result.output


class TestCLIAuth:
    """Test JWT token generation via the auth endpoint."""

    @pytest.mark.asyncio
    async def test_token_endpoint(self):
        """Test the /api/v1/auth/token endpoint directly."""
        from httpx import ASGITransport, AsyncClient

        from api.app import create_app

        app = create_app(dev_mode=True)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/token",
                json={"user": "john.doe", "team": "payments", "roles": ["admin"]},
            )
            assert response.status_code == 200
            data = response.json()
            assert "access_token" in data
            assert data["user"] == "john.doe"
            assert data["team"] == "payments"
            assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_token_works_for_authenticated_requests(self):
        """Test that a generated token is accepted by protected endpoints."""
        from httpx import ASGITransport, AsyncClient

        from api.app import create_app
        from api.middleware.auth import create_access_token

        app = create_app(dev_mode=False)  # Strict mode — requires valid JWT
        transport = ASGITransport(app=app)

        token = create_access_token(user="tester", team="platform", roles=["admin"])

        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # Without token — should fail
            response = await client.get("/api/v1/resources")
            assert response.status_code == 401

            # With token — should succeed
            response = await client.get(
                "/api/v1/resources",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 200
