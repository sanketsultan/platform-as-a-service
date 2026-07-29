"""
HTTP client for the Platform API.

Handles authentication, request formatting, and response parsing.
Used by the CLI commands.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

# Token storage location
TOKEN_FILE = Path.home() / ".platform" / "token"


class PlatformClient:
    """Synchronous HTTP client for the Platform API."""

    def __init__(self, base_url: str = "http://localhost:8000", token: str | None = None):
        self.base_url = base_url.rstrip("/")
        self._token = token or self._load_token()

    @property
    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def login(self, user: str, team: str, roles: list[str] | None = None) -> str:
        """Authenticate and store the token."""
        response = httpx.post(
            f"{self.base_url}/api/v1/auth/token",
            json={"user": user, "team": team, "roles": roles or ["user"]},
        )
        response.raise_for_status()
        data = response.json()
        self._token = data["access_token"]
        self._save_token(self._token)
        return self._token

    def create_resource(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Create a new resource."""
        response = httpx.post(
            f"{self.base_url}/api/v1/resources",
            json=payload,
            headers=self._headers,
        )
        response.raise_for_status()
        return response.json()

    def list_resources(
        self,
        team: str | None = None,
        environment: str | None = None,
        status: str | None = None,
        kind: str | None = None,
    ) -> dict[str, Any]:
        """List resources with optional filters."""
        params: dict[str, str] = {}
        if team:
            params["team"] = team
        if environment:
            params["environment"] = environment
        if status:
            params["status"] = status
        if kind:
            params["kind"] = kind

        response = httpx.get(
            f"{self.base_url}/api/v1/resources",
            params=params,
            headers=self._headers,
        )
        response.raise_for_status()
        return response.json()

    def get_resource(self, resource_id: str) -> dict[str, Any]:
        """Get a resource by ID."""
        response = httpx.get(
            f"{self.base_url}/api/v1/resources/{resource_id}",
            headers=self._headers,
        )
        response.raise_for_status()
        return response.json()

    def approve_resource(self, resource_id: str) -> dict[str, Any]:
        """Approve a resource."""
        response = httpx.post(
            f"{self.base_url}/api/v1/resources/{resource_id}/approve",
            headers=self._headers,
        )
        response.raise_for_status()
        return response.json()

    def provision_resource(self, resource_id: str) -> dict[str, Any]:
        """Start provisioning a resource."""
        response = httpx.post(
            f"{self.base_url}/api/v1/resources/{resource_id}/provision",
            headers=self._headers,
        )
        response.raise_for_status()
        return response.json()

    def delete_resource(self, resource_id: str) -> dict[str, Any]:
        """Decommission a resource."""
        response = httpx.delete(
            f"{self.base_url}/api/v1/resources/{resource_id}",
            headers=self._headers,
        )
        response.raise_for_status()
        return response.json()

    def get_compliance(self, resource_id: str) -> dict[str, Any]:
        """Get compliance status for a resource."""
        response = httpx.get(
            f"{self.base_url}/api/v1/resources/{resource_id}/compliance",
            headers=self._headers,
        )
        response.raise_for_status()
        return response.json()

    def get_events(self, resource_id: str) -> dict[str, Any]:
        """Get events for a resource."""
        response = httpx.get(
            f"{self.base_url}/api/v1/resources/{resource_id}/events",
            headers=self._headers,
        )
        response.raise_for_status()
        return response.json()

    def _load_token(self) -> str | None:
        """Load stored token from disk."""
        if TOKEN_FILE.exists():
            return TOKEN_FILE.read_text().strip()
        return None

    def _save_token(self, token: str) -> None:
        """Save token to disk."""
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_FILE.write_text(token)
        # Restrict permissions
        TOKEN_FILE.chmod(0o600)
