import uuid
from dataclasses import dataclass

from app.models.enums import ApiKeyScope, OrgRole
from app.models.identity import User


@dataclass(frozen=True)
class OrgContext:
    """The authenticated user acting within one organization, with their role there."""

    user: User
    org_id: uuid.UUID
    role: OrgRole


@dataclass(frozen=True)
class ApiKeyContext:
    """A program acting within one organization through an API key (Phase 6B).

    Not a person: there is no user and no role, only what the key was given: scopes, and either
    every deployment or a fixed set of them.
    """

    org_id: uuid.UUID
    key_id: uuid.UUID
    scopes: frozenset[ApiKeyScope]
    # None means every deployment of the organization.
    deployment_ids: frozenset[uuid.UUID] | None
    rate_limit_per_minute: int

    def may_call(self, deployment_id: uuid.UUID) -> bool:
        return self.deployment_ids is None or deployment_id in self.deployment_ids


@dataclass(frozen=True)
class ScheduleContext:
    """The scheduler acting for one schedule of one organization (Phase 6C). Not a person."""

    org_id: uuid.UUID
    schedule_id: uuid.UUID


@dataclass(frozen=True)
class WebhookContext:
    """A signed delivery to one webhook of one organization (Phase 6D). Not a person."""

    org_id: uuid.UUID
    webhook_id: uuid.UUID


# Whoever is acting: a signed-in person, an API key, a schedule, or a webhook.
Principal = OrgContext | ApiKeyContext | ScheduleContext | WebhookContext


def actor_user_id(ctx: Principal) -> uuid.UUID | None:
    """The person behind the action, or None when an API key, a schedule or a webhook did it."""
    return ctx.user.id if isinstance(ctx, OrgContext) else None
