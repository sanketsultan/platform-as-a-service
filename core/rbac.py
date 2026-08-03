"""
Role-Based Access Control (RBAC) system.

Defines roles, permissions, and authorization logic for the platform.

Roles:
- user: Can create and view their own team's resources, request provisioning
- admin: Can approve/reject, view all teams, manage resources across teams
- platform-admin: Full access — operations, system config, all admin powers

Permission matrix:
| Action              | user | admin | platform-admin |
|---------------------|------|-------|----------------|
| create resource     | own team | any team | any team |
| list resources      | own team | all   | all            |
| get resource        | own team | all   | all            |
| provision resource  | own team | all   | all            |
| approve resource    | -    | yes   | yes            |
| reject resource     | -    | yes   | yes            |
| delete resource     | own team (dev only) | all | all |
| view compliance     | own team | all   | all            |
| view events         | own team | all   | all            |
| run operations      | -    | -     | yes            |
| manage users        | -    | -     | yes            |
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel


class Role(StrEnum):
    """Platform roles."""

    USER = "user"
    ADMIN = "admin"
    PLATFORM_ADMIN = "platform-admin"


class Permission(StrEnum):
    """Granular permissions."""

    # Resource lifecycle
    RESOURCE_CREATE = "resource:create"
    RESOURCE_LIST = "resource:list"
    RESOURCE_GET = "resource:get"
    RESOURCE_PROVISION = "resource:provision"
    RESOURCE_APPROVE = "resource:approve"
    RESOURCE_REJECT = "resource:reject"
    RESOURCE_DELETE = "resource:delete"

    # Observability
    COMPLIANCE_VIEW = "compliance:view"
    EVENTS_VIEW = "events:view"

    # Operations
    OPERATIONS_VIEW = "operations:view"
    OPERATIONS_RUN = "operations:run"

    # Admin
    USERS_MANAGE = "users:manage"
    SYSTEM_CONFIG = "system:config"


# Role → Permissions mapping
ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.USER: {
        Permission.RESOURCE_CREATE,
        Permission.RESOURCE_LIST,
        Permission.RESOURCE_GET,
        Permission.RESOURCE_PROVISION,
        Permission.RESOURCE_DELETE,  # Restricted to own team + dev only in enforcer
        Permission.COMPLIANCE_VIEW,
        Permission.EVENTS_VIEW,
    },
    Role.ADMIN: {
        Permission.RESOURCE_CREATE,
        Permission.RESOURCE_LIST,
        Permission.RESOURCE_GET,
        Permission.RESOURCE_PROVISION,
        Permission.RESOURCE_APPROVE,
        Permission.RESOURCE_REJECT,
        Permission.RESOURCE_DELETE,
        Permission.COMPLIANCE_VIEW,
        Permission.EVENTS_VIEW,
        Permission.OPERATIONS_VIEW,
    },
    Role.PLATFORM_ADMIN: set(Permission),  # All permissions
}


class UserContext(BaseModel):
    """Authenticated user context extracted from JWT."""

    user: str
    team: str
    roles: list[str]

    @property
    def highest_role(self) -> Role:
        """Get the highest privilege role the user has."""
        if Role.PLATFORM_ADMIN in self.roles:
            return Role.PLATFORM_ADMIN
        if Role.ADMIN in self.roles:
            return Role.ADMIN
        return Role.USER

    @property
    def is_admin(self) -> bool:
        """User has admin or platform-admin role."""
        return self.highest_role in (Role.ADMIN, Role.PLATFORM_ADMIN)

    @property
    def is_platform_admin(self) -> bool:
        """User has platform-admin role."""
        return self.highest_role == Role.PLATFORM_ADMIN

    def has_permission(self, permission: Permission) -> bool:
        """Check if user has a specific permission."""
        role = self.highest_role
        return permission in ROLE_PERMISSIONS.get(role, set())

    def can_access_team(self, team: str) -> bool:
        """Check if user can access resources belonging to a specific team."""
        if self.is_admin:
            return True  # Admins see all teams
        return self.team == team

    def can_delete_resource(self, resource_team: str, environment: str) -> bool:
        """Check delete permission with environment restriction for users."""
        if self.is_admin:
            return True
        # Regular users can only delete their own team's dev resources
        return self.team == resource_team and environment == "development"


class AuthorizationError(Exception):
    """Raised when a user lacks permission for an action."""

    def __init__(self, user: str, permission: str, detail: str = ""):
        self.user = user
        self.permission = permission
        self.detail = detail
        msg = f"User '{user}' lacks permission '{permission}'"
        if detail:
            msg += f": {detail}"
        super().__init__(msg)


def authorize(user_ctx: UserContext, permission: Permission, resource_team: str | None = None) -> None:
    """
    Check authorization — raises AuthorizationError if denied.

    Args:
        user_ctx: Authenticated user context
        permission: Required permission
        resource_team: Team that owns the resource (for team-scoping)
    """
    # Check base permission
    if not user_ctx.has_permission(permission):
        raise AuthorizationError(
            user=user_ctx.user,
            permission=permission,
            detail=f"Role '{user_ctx.highest_role}' does not have this permission",
        )

    # Check team scoping (users can only access their own team)
    if resource_team and not user_ctx.can_access_team(resource_team):
        raise AuthorizationError(
            user=user_ctx.user,
            permission=permission,
            detail=f"Cannot access team '{resource_team}' resources (your team: '{user_ctx.team}')",
        )
