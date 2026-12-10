import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.context import OrgContext
from app.api.deps import SessionDep, require
from app.core.permissions import Permission
from app.schemas.common import Page
from app.schemas.webhook import (
    DeliveryRead,
    WebhookCreate,
    WebhookRead,
    WebhookUpdate,
    WebhookWithSecret,
)
from app.services import webhooks as webhook_service

router = APIRouter(prefix="/organizations/{org_id}/webhooks", tags=["webhooks"])

CanView = Annotated[OrgContext, Depends(require(Permission.WEBHOOKS_VIEW))]
CanManage = Annotated[OrgContext, Depends(require(Permission.WEBHOOKS_MANAGE))]

LimitQuery = Annotated[int, Query(ge=1, le=100)]
OffsetQuery = Annotated[int, Query(ge=0)]


@router.post("", response_model=WebhookWithSecret, status_code=201)
async def create_webhook(
    body: WebhookCreate, ctx: CanManage, session: SessionDep
) -> WebhookWithSecret:
    """Give a deployment a public address that starts a run for each signed delivery.

    The answer holds the signing secret. It is shown this once and can never be read again:
    rotate it to get a new one.
    """
    return await webhook_service.create(session, ctx, body)


@router.get("", response_model=Page[WebhookRead])
async def list_webhooks(
    ctx: CanView,
    session: SessionDep,
    deployment_id: uuid.UUID | None = None,
    limit: LimitQuery = 50,
    offset: OffsetQuery = 0,
) -> Page[WebhookRead]:
    items, total = await webhook_service.list_webhooks(
        session, ctx, deployment_id=deployment_id, limit=limit, offset=offset
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{webhook_id}", response_model=WebhookRead)
async def get_webhook(webhook_id: uuid.UUID, ctx: CanView, session: SessionDep) -> WebhookRead:
    return await webhook_service.get(session, ctx, webhook_id)


@router.patch("/{webhook_id}", response_model=WebhookRead)
async def update_webhook(
    webhook_id: uuid.UUID, body: WebhookUpdate, ctx: CanManage, session: SessionDep
) -> WebhookRead:
    """Change the name, the instruction or the rate limit (null goes back to the default)."""
    return await webhook_service.update(session, ctx, webhook_id, body)


@router.post("/{webhook_id}/rotate-secret", response_model=WebhookWithSecret)
async def rotate_webhook_secret(
    webhook_id: uuid.UUID, ctx: CanManage, session: SessionDep
) -> WebhookWithSecret:
    """Replace the signing secret. The old one stops working at once; the new one is shown once."""
    return await webhook_service.rotate_secret(session, ctx, webhook_id)


@router.post("/{webhook_id}/enable", response_model=WebhookRead)
async def enable_webhook(webhook_id: uuid.UUID, ctx: CanManage, session: SessionDep) -> WebhookRead:
    return await webhook_service.set_enabled(session, ctx, webhook_id, True)


@router.post("/{webhook_id}/disable", response_model=WebhookRead)
async def disable_webhook(
    webhook_id: uuid.UUID, ctx: CanManage, session: SessionDep
) -> WebhookRead:
    """Refuse every delivery (with the same 401 as an unknown address) until switched on again."""
    return await webhook_service.set_enabled(session, ctx, webhook_id, False)


@router.delete("/{webhook_id}", status_code=204)
async def delete_webhook(webhook_id: uuid.UUID, ctx: CanManage, session: SessionDep) -> Response:
    """Delete the webhook and its delivery records. Runs it already started are kept."""
    await webhook_service.delete(session, ctx, webhook_id)
    return Response(status_code=204)


@router.get("/{webhook_id}/deliveries", response_model=Page[DeliveryRead])
async def list_deliveries(
    webhook_id: uuid.UUID,
    ctx: CanView,
    session: SessionDep,
    limit: LimitQuery = 50,
    offset: OffsetQuery = 0,
) -> Page[DeliveryRead]:
    """Events that started a run, newest first, kept for a few days. Never their contents."""
    items, total = await webhook_service.list_deliveries(session, ctx, webhook_id, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)
