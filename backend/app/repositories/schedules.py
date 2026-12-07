import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.deployments import Deployment
from app.models.enums import FireOutcome
from app.models.schedules import Schedule, ScheduleDue, ScheduleFire


async def get(
    session: AsyncSession,
    org_id: uuid.UUID,
    schedule_id: uuid.UUID,
    *,
    lock: bool = False,
    skip_locked: bool = False,
) -> Schedule | None:
    """`lock` serializes changes to one schedule; with `skip_locked` a schedule someone else is
    working on is treated as absent, which is what lets several schedulers share the work."""
    statement = select(Schedule).where(Schedule.org_id == org_id, Schedule.id == schedule_id)
    if lock:
        statement = statement.with_for_update(skip_locked=skip_locked)
    return await session.scalar(statement)


async def count(session: AsyncSession, org_id: uuid.UUID) -> int:
    total = await session.scalar(
        select(func.count()).select_from(Schedule).where(Schedule.org_id == org_id)
    )
    return int(total or 0)


async def list_with_deployment(
    session: AsyncSession,
    org_id: uuid.UUID,
    *,
    deployment_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[Schedule, str, str]], int]:
    """Newest first, each with its deployment's name and slug."""
    base = (
        select(Schedule, Deployment.name, Deployment.slug)
        .join(
            Deployment,
            (Deployment.id == Schedule.deployment_id) & (Deployment.org_id == Schedule.org_id),
        )
        .where(Schedule.org_id == org_id)
    )
    if deployment_id is not None:
        base = base.where(Schedule.deployment_id == deployment_id)
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = (
        await session.execute(
            base.order_by(Schedule.created_at.desc(), Schedule.id).limit(limit).offset(offset)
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


async def last_fires(
    session: AsyncSession, org_id: uuid.UUID, schedule_ids: list[uuid.UUID]
) -> dict[uuid.UUID, ScheduleFire]:
    """The most recent fire of each schedule, by the moment it was meant for."""
    if not schedule_ids:
        return {}
    newest = (
        select(
            ScheduleFire.schedule_id,
            func.max(ScheduleFire.scheduled_for).label("scheduled_for"),
        )
        .where(ScheduleFire.org_id == org_id, ScheduleFire.schedule_id.in_(schedule_ids))
        .group_by(ScheduleFire.schedule_id)
        .subquery()
    )
    rows = await session.scalars(
        select(ScheduleFire).join(
            newest,
            (ScheduleFire.schedule_id == newest.c.schedule_id)
            & (ScheduleFire.scheduled_for == newest.c.scheduled_for),
        )
    )
    return {fire.schedule_id: fire for fire in rows}


async def list_fires(
    session: AsyncSession, org_id: uuid.UUID, schedule_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[ScheduleFire], int]:
    base = select(ScheduleFire).where(
        ScheduleFire.org_id == org_id, ScheduleFire.schedule_id == schedule_id
    )
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = await session.scalars(
        base.order_by(ScheduleFire.scheduled_for.desc()).limit(limit).offset(offset)
    )
    return list(rows), int(total or 0)


async def record_fire(
    session: AsyncSession,
    org_id: uuid.UUID,
    schedule_id: uuid.UUID,
    scheduled_for: datetime,
    outcome: FireOutcome,
    *,
    reason: str | None = None,
    message: str | None = None,
    run_id: uuid.UUID | None = None,
) -> bool:
    """Record what happened at one moment. False if that moment was already recorded."""
    result = await session.execute(
        insert(ScheduleFire)
        .values(
            org_id=org_id,
            schedule_id=schedule_id,
            scheduled_for=scheduled_for,
            outcome=outcome,
            reason=reason,
            message=message[:500] if message else None,
            run_id=run_id,
        )
        .on_conflict_do_nothing(constraint="uq_schedule_fires_schedule_id_scheduled_for")
        .returning(ScheduleFire.id)
    )
    return result.first() is not None


async def advance(
    session: AsyncSession,
    org_id: uuid.UUID,
    schedule_id: uuid.UUID,
    *,
    expected_next: datetime,
    new_next: datetime,
    last_fire_at: datetime,
    missed: int,
) -> bool:
    """Move the schedule on, but only if nobody else has: compare-and-set on the moment it was due.

    False means another scheduler (or an edit) got there first, and nothing is changed.
    """
    result = await session.execute(
        update(Schedule)
        .where(
            Schedule.org_id == org_id,
            Schedule.id == schedule_id,
            Schedule.enabled.is_(True),
            Schedule.next_fire_at == expected_next,
        )
        .values(
            next_fire_at=new_next,
            last_fire_at=last_fire_at,
            missed_total=Schedule.missed_total + missed,
        )
        .returning(Schedule.id)
    )
    return result.first() is not None


async def disable_for_deployment(
    session: AsyncSession, org_id: uuid.UUID, deployment_id: uuid.UUID
) -> list[uuid.UUID]:
    """Switch off every enabled schedule of a deployment (it was retired)."""
    result = await session.execute(
        update(Schedule)
        .where(
            Schedule.org_id == org_id,
            Schedule.deployment_id == deployment_id,
            Schedule.enabled.is_(True),
        )
        .values(enabled=False, next_fire_at=None)
        .returning(Schedule.id)
    )
    return [row[0] for row in result]


async def due(
    session: AsyncSession, now: datetime, limit: int
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """(organization, schedule) of what is due, oldest first, across every organization.

    Reads `schedule_due`, which holds only ids and times (see the model). What to do about each is
    decided afterwards, inside that organization's own context.
    """
    rows = await session.execute(
        select(ScheduleDue.org_id, ScheduleDue.schedule_id)
        .where(ScheduleDue.next_fire_at <= now)
        .order_by(ScheduleDue.next_fire_at)
        .limit(limit)
    )
    return [(row[0], row[1]) for row in rows]
