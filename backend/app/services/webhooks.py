"""Webhooks (Phase 6D): the management side. Create, change, rotate the secret, switch on and off,
delete, and look at what was delivered.

What happens when a delivery arrives is in `services/webhook_receiver.py`.

The signing secret is generated here, sealed by `services/credentials.py` and shown exactly once,
in the answer to creating the webhook or rotating its secret. It is never in a list, a read, a log
or an audit entry.
"""

import uuid

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.context import OrgContext
from app.core import webhook_signature
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.enums import DeploymentStatus
from app.models.webhooks import Webhook
from app.repositories import deployments as deployment_repo
from app.repositories import webhooks as webhook_repo
from app.schemas.webhook import (
    DeliveryRead,
    WebhookCreate,
    WebhookRead,
    WebhookUpdate,
    WebhookWithSecret,
)
from app.services import audit, credentials


def _not_found() -> ApiError:
    return ApiError(404, "webhook_not_found", "Webhook not found.")


def path_of(webhook_id: uuid.UUID) -> str:
    return f"/api/v1/hooks/{webhook_id}"


def _check_rate_limit(value: int | None) -> None:
    maximum = get_settings().webhook_max_rate_limit_per_minute
    if value is not None and value > maximum:
        raise ApiError(
            422,
            "rate_limit_too_high",
            f"A webhook may accept at most {maximum} deliveries per minute.",
        )


def _read(webhook: Webhook, deployment_name: str, deployment_slug: str) -> WebhookRead:
    return WebhookRead(
        id=webhook.id,
        deployment_id=webhook.deployment_id,
        deployment_name=deployment_name,
        deployment_slug=deployment_slug,
        name=webhook.name,
        instruction=webhook.instruction,
        enabled=webhook.enabled,
        path=path_of(webhook.id),
        secret_rotated_at=webhook.secret_rotated_at,
        rate_limit_per_minute=webhook.rate_limit_per_minute,
        effective_rate_limit_per_minute=(
            webhook.rate_limit_per_minute or get_settings().webhook_default_rate_limit_per_minute
        ),
        accepted_total=webhook.accepted_total,
        rejected_total=webhook.rejected_total,
        refused_total=webhook.refused_total,
        last_delivery_at=webhook.last_delivery_at,
        created_at=webhook.created_at,
    )


async def _read_one(session: AsyncSession, ctx: OrgContext, webhook: Webhook) -> WebhookRead:
    await session.refresh(webhook)
    labels = await webhook_repo.deployment_labels(session, ctx.org_id, webhook.deployment_id)
    name, slug = labels if labels else ("", "")
    return _read(webhook, name, slug)


async def _load(
    session: AsyncSession, ctx: OrgContext, webhook_id: uuid.UUID, *, lock: bool = False
) -> Webhook:
    webhook = await webhook_repo.get(session, ctx.org_id, webhook_id, lock=lock)
    if webhook is None:
        raise _not_found()
    return webhook


async def create(session: AsyncSession, ctx: OrgContext, body: WebhookCreate) -> WebhookWithSecret:
    deployment = await deployment_repo.get(session, ctx.org_id, body.deployment_id)
    if deployment is None:
        raise ApiError(404, "deployment_not_found", "Deployment not found.")
    if deployment.status is DeploymentStatus.RETIRED:
        raise ApiError(409, "deployment_retired", "A retired deployment cannot be given a webhook.")
    limit = get_settings().max_webhooks_per_org
    if await webhook_repo.count(session, ctx.org_id) >= limit:
        raise ApiError(
            409, "webhook_limit_reached", f"An organization can have at most {limit} webhooks."
        )
    _check_rate_limit(body.rate_limit_per_minute)

    # The id is chosen here because the secret is sealed to it before the row exists.
    webhook_id = uuid.uuid4()
    secret = webhook_signature.new_secret()
    sealed, key_version = credentials.seal_webhook_secret(ctx.org_id, webhook_id, secret)
    webhook = Webhook(
        id=webhook_id,
        org_id=ctx.org_id,
        deployment_id=deployment.id,
        name=body.name,
        instruction=body.instruction,
        enabled=body.enabled,
        encrypted_secret=sealed,
        secret_key_version=key_version,
        rate_limit_per_minute=body.rate_limit_per_minute,
        created_by_id=ctx.user.id,
    )
    session.add(webhook)
    await session.flush()
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="webhook.created",
        resource_type="webhook",
        resource_id=webhook.id,
        details={"name": webhook.name, "deployment": deployment.slug, "enabled": webhook.enabled},
    )
    await session.commit()
    read = await _read_one(session, ctx, webhook)
    return WebhookWithSecret(**read.model_dump(), secret=secret)


async def get(session: AsyncSession, ctx: OrgContext, webhook_id: uuid.UUID) -> WebhookRead:
    return await _read_one(session, ctx, await _load(session, ctx, webhook_id))


async def list_webhooks(
    session: AsyncSession,
    ctx: OrgContext,
    *,
    deployment_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[WebhookRead], int]:
    rows, total = await webhook_repo.list_with_deployment(
        session, ctx.org_id, deployment_id=deployment_id, limit=limit, offset=offset
    )
    return [_read(w, name, slug) for w, name, slug in rows], total


async def update(
    session: AsyncSession, ctx: OrgContext, webhook_id: uuid.UUID, body: WebhookUpdate
) -> WebhookRead:
    webhook = await _load(session, ctx, webhook_id, lock=True)
    changes = body.model_dump(exclude_unset=True)
    if "rate_limit_per_minute" in changes:
        _check_rate_limit(changes["rate_limit_per_minute"])
    for field, value in changes.items():
        setattr(webhook, field, value)
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="webhook.updated",
        resource_type="webhook",
        resource_id=webhook.id,
        details={"fields": sorted(changes)},  # which fields, never the instruction itself
    )
    await session.commit()
    return await _read_one(session, ctx, webhook)


async def rotate_secret(
    session: AsyncSession, ctx: OrgContext, webhook_id: uuid.UUID
) -> WebhookWithSecret:
    """A new secret, effective at once: deliveries signed with the old one are refused from now."""
    webhook = await _load(session, ctx, webhook_id, lock=True)
    secret = webhook_signature.new_secret()
    sealed, key_version = credentials.seal_webhook_secret(ctx.org_id, webhook.id, secret)
    webhook.encrypted_secret = sealed
    webhook.secret_key_version = key_version
    webhook.secret_rotated_at = func.now()  # the database's clock, like every other timestamp
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="webhook.secret_rotated",
        resource_type="webhook",
        resource_id=webhook.id,
    )
    await session.commit()
    read = await _read_one(session, ctx, webhook)
    return WebhookWithSecret(**read.model_dump(), secret=secret)


async def set_enabled(
    session: AsyncSession, ctx: OrgContext, webhook_id: uuid.UUID, enabled: bool
) -> WebhookRead:
    webhook = await _load(session, ctx, webhook_id, lock=True)
    if webhook.enabled == enabled:
        return await _read_one(session, ctx, webhook)  # nothing to do, and nothing to audit
    if enabled:
        deployment = await deployment_repo.get(session, ctx.org_id, webhook.deployment_id)
        if deployment is None or deployment.status is DeploymentStatus.RETIRED:
            raise ApiError(
                409, "deployment_retired", "A retired deployment cannot be given a webhook."
            )
    webhook.enabled = enabled
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="webhook.enabled" if enabled else "webhook.disabled",
        resource_type="webhook",
        resource_id=webhook.id,
    )
    await session.commit()
    return await _read_one(session, ctx, webhook)


async def delete(session: AsyncSession, ctx: OrgContext, webhook_id: uuid.UUID) -> None:
    """Delete the webhook and its delivery records. Runs it already started are kept."""
    webhook = await _load(session, ctx, webhook_id, lock=True)
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="webhook.deleted",
        resource_type="webhook",
        resource_id=webhook.id,
        details={"name": webhook.name},
    )
    await session.delete(webhook)
    await session.commit()


async def list_deliveries(
    session: AsyncSession, ctx: OrgContext, webhook_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[DeliveryRead], int]:
    await _load(session, ctx, webhook_id)
    rows, total = await webhook_repo.list_events(session, ctx.org_id, webhook_id, limit, offset)
    return [
        DeliveryRead(
            id=event.id,
            event_id=event.event_id,
            run_id=event.run_id,
            run_status=status,
            received_at=event.received_at,
        )
        for event, status in rows
    ], total


async def disable_for_retired_deployment(
    session: AsyncSession, ctx: OrgContext, deployment_id: uuid.UUID
) -> None:
    """A retired deployment can never run again, so its webhooks are switched off (no commit)."""
    for webhook_id in await webhook_repo.disable_for_deployment(session, ctx.org_id, deployment_id):
        await audit.record(
            session,
            org_id=ctx.org_id,
            actor_id=ctx.user.id,
            action="webhook.disabled",
            resource_type="webhook",
            resource_id=webhook_id,
            details={"reason": "deployment_retired"},
        )
