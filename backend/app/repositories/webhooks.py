import uuid
from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.deployments import Deployment
from app.models.enums import RunStatus
from app.models.runs import AgentRun
from app.models.webhooks import Webhook, WebhookEvent


async def get(
    session: AsyncSession, org_id: uuid.UUID, webhook_id: uuid.UUID, *, lock: bool = False
) -> Webhook | None:
    statement = select(Webhook).where(Webhook.org_id == org_id, Webhook.id == webhook_id)
    if lock:
        statement = statement.with_for_update()
    return await session.scalar(statement)


async def find_for_delivery(session: AsyncSession, webhook_id: uuid.UUID) -> Webhook | None:
    """The webhook a delivery is addressed to, before its organization is known.

    The session must carry `app.webhook_id`; row level security then shows this one row and
    nothing else (migration 0018).
    """
    return await session.scalar(select(Webhook).where(Webhook.id == webhook_id))


async def count(session: AsyncSession, org_id: uuid.UUID) -> int:
    total = await session.scalar(
        select(func.count()).select_from(Webhook).where(Webhook.org_id == org_id)
    )
    return int(total or 0)


async def list_with_deployment(
    session: AsyncSession,
    org_id: uuid.UUID,
    *,
    deployment_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[Webhook, str, str]], int]:
    """Newest first, each with its deployment's name and slug."""
    base = (
        select(Webhook, Deployment.name, Deployment.slug)
        .join(
            Deployment,
            (Deployment.id == Webhook.deployment_id) & (Deployment.org_id == Webhook.org_id),
        )
        .where(Webhook.org_id == org_id)
    )
    if deployment_id is not None:
        base = base.where(Webhook.deployment_id == deployment_id)
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = (
        await session.execute(
            base.order_by(Webhook.created_at.desc(), Webhook.id).limit(limit).offset(offset)
        )
    ).all()
    return [(row[0], row[1], row[2]) for row in rows], int(total or 0)


async def deployment_labels(
    session: AsyncSession, org_id: uuid.UUID, deployment_id: uuid.UUID
) -> tuple[str, str] | None:
    row = (
        await session.execute(
            select(Deployment.name, Deployment.slug).where(
                Deployment.org_id == org_id, Deployment.id == deployment_id
            )
        )
    ).first()
    return None if row is None else (row[0], row[1])


async def count_rejected(session: AsyncSession, org_id: uuid.UUID, webhook_id: uuid.UUID) -> None:
    """A delivery that failed its signature or time check: counted, never stored."""
    await session.execute(
        update(Webhook)
        .where(Webhook.org_id == org_id, Webhook.id == webhook_id)
        .values(rejected_total=Webhook.rejected_total + 1)
    )


async def count_refused(session: AsyncSession, org_id: uuid.UUID, webhook_id: uuid.UUID) -> None:
    """A genuine delivery that could not start a run (a quota, a paused deployment...)."""
    await session.execute(
        update(Webhook)
        .where(Webhook.org_id == org_id, Webhook.id == webhook_id)
        .values(refused_total=Webhook.refused_total + 1, last_delivery_at=func.now())
    )


async def count_accepted(session: AsyncSession, org_id: uuid.UUID, webhook_id: uuid.UUID) -> None:
    await session.execute(
        update(Webhook)
        .where(Webhook.org_id == org_id, Webhook.id == webhook_id)
        .values(accepted_total=Webhook.accepted_total + 1, last_delivery_at=func.now())
    )


async def get_event(
    session: AsyncSession, org_id: uuid.UUID, webhook_id: uuid.UUID, event_id: str
) -> WebhookEvent | None:
    return await session.scalar(
        select(WebhookEvent).where(
            WebhookEvent.org_id == org_id,
            WebhookEvent.webhook_id == webhook_id,
            WebhookEvent.event_id == event_id,
        )
    )


async def record_event(
    session: AsyncSession,
    org_id: uuid.UUID,
    webhook_id: uuid.UUID,
    event_id: str,
    run_id: uuid.UUID,
) -> bool:
    """Record that an event started a run. False if it was already recorded."""
    result = await session.execute(
        insert(WebhookEvent)
        .values(org_id=org_id, webhook_id=webhook_id, event_id=event_id, run_id=run_id)
        .on_conflict_do_nothing(constraint="uq_webhook_events_webhook_id_event_id")
        .returning(WebhookEvent.id)
    )
    return result.first() is not None


async def prune_events(
    session: AsyncSession, org_id: uuid.UUID, webhook_id: uuid.UUID, before: datetime
) -> None:
    """Forget event ids older than the retention period (their runs are kept)."""
    await session.execute(
        delete(WebhookEvent).where(
            WebhookEvent.org_id == org_id,
            WebhookEvent.webhook_id == webhook_id,
            WebhookEvent.received_at < before,
        )
    )


async def list_events(
    session: AsyncSession, org_id: uuid.UUID, webhook_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[tuple[WebhookEvent, RunStatus | None]], int]:
    """Newest first, each with the current status of the run it started."""
    base = (
        select(WebhookEvent, AgentRun.status)
        .outerjoin(
            AgentRun,
            (AgentRun.id == WebhookEvent.run_id) & (AgentRun.org_id == WebhookEvent.org_id),
        )
        .where(WebhookEvent.org_id == org_id, WebhookEvent.webhook_id == webhook_id)
    )
    total = await session.scalar(
        select(func.count())
        .select_from(WebhookEvent)
        .where(WebhookEvent.org_id == org_id, WebhookEvent.webhook_id == webhook_id)
    )
    rows = (
        await session.execute(
            base.order_by(WebhookEvent.received_at.desc(), WebhookEvent.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return [(row[0], row[1]) for row in rows], int(total or 0)


async def disable_for_deployment(
    session: AsyncSession, org_id: uuid.UUID, deployment_id: uuid.UUID
) -> list[uuid.UUID]:
    """Switch off every enabled webhook of a deployment (it was retired)."""
    result = await session.execute(
        update(Webhook)
        .where(
            Webhook.org_id == org_id,
            Webhook.deployment_id == deployment_id,
            Webhook.enabled.is_(True),
        )
        .values(enabled=False)
        .returning(Webhook.id)
    )
    return [row[0] for row in result]
