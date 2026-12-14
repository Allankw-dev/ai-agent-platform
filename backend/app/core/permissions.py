"""Role-based access control within an organization.

Roles form a hierarchy: owner > admin > developer > member. The API enforces roles; the database
separately enforces that nobody can reach another organization's data.
"""

import enum

from app.models.enums import OrgRole

ROLE_RANK: dict[OrgRole, int] = {
    OrgRole.OWNER: 4,
    OrgRole.ADMIN: 3,
    OrgRole.DEVELOPER: 2,
    OrgRole.MEMBER: 1,
}


class Permission(enum.StrEnum):
    ORG_UPDATE = "org:update"
    ORG_DELETE = "org:delete"
    MEMBERS_VIEW = "members:view"
    MEMBERS_MANAGE = "members:manage"  # invite, change roles, remove, list invitations
    AGENTS_VIEW = "agents:view"
    AGENTS_MANAGE = "agents:manage"  # create, edit, version, roll back, duplicate, enable, delete
    API_KEYS_MANAGE = "api_keys:manage"  # see, create, rotate and revoke API keys
    DEPLOYMENTS_VIEW = "deployments:view"  # see deployments and their release history
    DEPLOYMENTS_MANAGE = "deployments:manage"  # publish, roll back, pause, resume, retire, rename
    SCHEDULES_VIEW = "schedules:view"  # see schedules and what happened at each moment
    SCHEDULES_MANAGE = "schedules:manage"  # create, change, enable, disable and delete schedules
    WEBHOOKS_VIEW = "webhooks:view"  # see webhooks, their addresses and what was delivered
    WEBHOOKS_MANAGE = "webhooks:manage"  # create, change, rotate the secret, enable, delete
    RUNS_VIEW = "runs:view"
    RUNS_CREATE = "runs:create"  # start and cancel runs
    RUNS_STOP = "runs:stop"  # emergency stop: cancel every open run and refuse new ones; resume
    APPROVALS_VIEW = "approvals:view"  # see approval requests and their exact arguments
    APPROVALS_DECIDE = "approvals:decide"  # approve or reject an agent's action
    ACTIVITY_VIEW = "activity:view"  # what agents did and who allowed it
    INTEGRATIONS_VIEW = "integrations:view"  # list integrations (never their secrets)
    INTEGRATIONS_MANAGE = "integrations:manage"  # add, edit, delete; save or remove a secret
    USAGE_VIEW = "usage:view"  # token and cost totals, and where they went
    LIMITS_VIEW = "limits:view"  # the organization's run limits and daily quotas
    LIMITS_MANAGE = "limits:manage"  # change or reset them


_ALL = frozenset(OrgRole)

GRANTS: dict[Permission, frozenset[OrgRole]] = {
    Permission.ORG_UPDATE: frozenset({OrgRole.OWNER, OrgRole.ADMIN}),
    Permission.ORG_DELETE: frozenset({OrgRole.OWNER}),
    Permission.MEMBERS_VIEW: _ALL,
    Permission.MEMBERS_MANAGE: frozenset({OrgRole.OWNER, OrgRole.ADMIN}),
    Permission.AGENTS_VIEW: _ALL,
    Permission.AGENTS_MANAGE: frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}),
    # Keys are secrets that act for the organization, so only owners and admins handle them.
    Permission.API_KEYS_MANAGE: frozenset({OrgRole.OWNER, OrgRole.ADMIN}),
    Permission.DEPLOYMENTS_VIEW: _ALL,
    Permission.DEPLOYMENTS_MANAGE: frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}),
    Permission.SCHEDULES_VIEW: _ALL,
    Permission.SCHEDULES_MANAGE: frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}),
    # Like schedules: an unattended trigger of a deployment. Everyone can see them; the signing
    # secret is shown once, to whoever creates or rotates it, and never again.
    Permission.WEBHOOKS_VIEW: _ALL,
    Permission.WEBHOOKS_MANAGE: frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}),
    Permission.RUNS_VIEW: _ALL,
    Permission.RUNS_CREATE: frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}),
    # Stopping everything is a big switch, so only owners and admins have it (developers can still
    # cancel the runs they can see, one at a time).
    Permission.RUNS_STOP: frozenset({OrgRole.OWNER, OrgRole.ADMIN}),
    # Developers can see what is waiting (they can already see run steps, which hold the same
    # arguments) but only owners and admins decide. The agent itself can never decide: deciding
    # needs a signed-in person's token.
    Permission.APPROVALS_VIEW: frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}),
    Permission.APPROVALS_DECIDE: frozenset({OrgRole.OWNER, OrgRole.ADMIN}),
    # It shows approvals and who changed what, so the same people who may see approvals.
    Permission.ACTIVITY_VIEW: frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}),
    # Developers can see which integrations exist (to pick one for an agent's tool) but cannot
    # change them or their secrets. Members cannot see them at all.
    Permission.INTEGRATIONS_VIEW: frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}),
    Permission.INTEGRATIONS_MANAGE: frozenset({OrgRole.OWNER, OrgRole.ADMIN}),
    # Developers start the runs that use the quota, so they can see the usage and the limits (a
    # refused run quotes them anyway); only owners and admins change them.
    Permission.USAGE_VIEW: frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}),
    Permission.LIMITS_VIEW: frozenset({OrgRole.OWNER, OrgRole.ADMIN, OrgRole.DEVELOPER}),
    Permission.LIMITS_MANAGE: frozenset({OrgRole.OWNER, OrgRole.ADMIN}),
}


def has_permission(role: OrgRole, permission: Permission) -> bool:
    return role in GRANTS[permission]


def can_manage(actor: OrgRole, target: OrgRole) -> bool:
    """May `actor` change or remove someone currently holding `target`?"""
    return actor is OrgRole.OWNER or ROLE_RANK[actor] > ROLE_RANK[target]


def can_assign(actor: OrgRole, new_role: OrgRole) -> bool:
    """May `actor` hand out `new_role`? Only owners can create peers or superiors."""
    return actor is OrgRole.OWNER or ROLE_RANK[new_role] < ROLE_RANK[actor]
