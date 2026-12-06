"""Schedules (Phase 6C): run a deployment on a cron schedule, in a time zone.

This is the management side (create, change, switch on and off, delete, look at the history). What
happens when a schedule falls due is in `engine/scheduler.py`.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.context import OrgContext
from app.core import cron
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.enums import DeploymentStatus
from app.models.schedules import Schedule, ScheduleFire
from app.repositories import deployments as deployment_repo
from app.repositories import schedules as schedule_repo
from app.schemas.schedule import (
    FireRead,
    FireSummary,
    Moment,
    PreviewRequest,
    ScheduleCreate,
    SchedulePreview,
    ScheduleRead,
    ScheduleUpdate,
)
from app.services import audit


def _not_found() -> ApiError:
    return ApiError(404, "schedule_not_found", "Schedule not found.")


def _invalid(exc: cron.CronError) -> ApiError:
    return ApiError(422, "invalid_schedule", str(exc))


def check(expression: str, tz: str) -> str:
    """Validate a schedule's expression, zone and frequency; return the normalized expression."""
    try:
        cleaned = cron.validate(expression, tz)
        smallest = cron.smallest_gap_seconds(cleaned, tz, datetime.now(UTC))
    except cron.CronError as exc:
        raise _invalid(exc) from exc
    minimum = get_settings().schedule_min_interval_seconds
    if smallest < minimum:
        raise ApiError(
            422,
            "schedule_too_frequent",
            f"A schedule must wait at least {minimum // 60} minutes between runs "
            f"(this one can run {int(smallest)} seconds after the previous one).",
        )
    return cleaned


def _read(
    schedule: Schedule,
    deployment_name: str,
    deployment_slug: str,
    last: ScheduleFire | None,
) -> ScheduleRead:
    next_local = (
        schedule.next_fire_at.astimezone(cron.zone(schedule.timezone)).isoformat()
        if schedule.next_fire_at
        else None
    )
    return ScheduleRead(
        id=schedule.id,
        deployment_id=schedule.deployment_id,
        deployment_name=deployment_name,
        deployment_slug=deployment_slug,
        name=schedule.name,
        cron=schedule.cron,
        timezone=schedule.timezone,
        message=schedule.message,
        catch_up=schedule.catch_up,
        enabled=schedule.enabled,
        next_fire_at=schedule.next_fire_at,
        next_fire_local=next_local,
        last_fire_at=schedule.last_fire_at,
        missed_total=schedule.missed_total,
        last_fire=(
            FireSummary(scheduled_for=last.scheduled_for, outcome=last.outcome, reason=last.reason)
            if last
            else None
        ),
        created_at=schedule.created_at,
    )


async def _read_one(session: AsyncSession, ctx: OrgContext, schedule: Schedule) -> ScheduleRead:
    labels = await schedule_repo.deployment_labels(session, ctx.org_id, schedule.deployment_id)
    name, slug = labels if labels else ("", "")
    last = (await schedule_repo.last_fires(session, ctx.org_id, [schedule.id])).get(schedule.id)
    return _read(schedule, name, slug, last)


async def _load(
    session: AsyncSession, ctx: OrgContext, schedule_id: uuid.UUID, *, lock: bool = False
) -> Schedule:
    schedule = await schedule_repo.get(session, ctx.org_id, schedule_id, lock=lock)
    if schedule is None:
        raise _not_found()
    return schedule


async def preview(body: PreviewRequest) -> SchedulePreview:
    """The next few moments of an expression, so a person can see what it means before saving."""
    cleaned = check(body.cron, body.timezone)
    zone = cron.zone(body.timezone)
    moments = cron.upcoming(cleaned, body.timezone, datetime.now(UTC), body.count)
    return SchedulePreview(
        cron=cleaned,
        timezone=body.timezone,
        moments=[Moment(utc=m, local=m.astimezone(zone).isoformat()) for m in moments],
    )


async def create(session: AsyncSession, ctx: OrgContext, body: ScheduleCreate) -> ScheduleRead:
    deployment = await deployment_repo.get(session, ctx.org_id, body.deployment_id)
    if deployment is None:
        raise ApiError(404, "deployment_not_found", "Deployment not found.")
    if deployment.status is DeploymentStatus.RETIRED:
        raise ApiError(409, "deployment_retired", "A retired deployment cannot be scheduled.")
    limit = get_settings().max_schedules_per_org
    if await schedule_repo.count(session, ctx.org_id) >= limit:
        raise ApiError(
            409,
            "schedule_limit_reached",
            f"An organization can have at most {limit} schedules.",
        )
    cleaned = check(body.cron, body.timezone)
    schedule = Schedule(
        org_id=ctx.org_id,
        deployment_id=deployment.id,
        name=body.name,
        cron=cleaned,
        timezone=body.timezone,
        message=body.message,
        catch_up=body.catch_up,
        enabled=body.enabled,
        next_fire_at=(
            cron.next_after(cleaned, body.timezone, datetime.now(UTC)) if body.enabled else None
        ),
        created_by_id=ctx.user.id,
    )
    session.add(schedule)
    await session.flush()
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="schedule.created",
        resource_type="schedule",
        resource_id=schedule.id,
        details={
            "name": schedule.name,
            "deployment": deployment.slug,
            "cron": cleaned,
            "timezone": schedule.timezone,
            "enabled": schedule.enabled,
        },
    )
    await session.commit()
    return await _read_one(session, ctx, schedule)


async def get(session: AsyncSession, ctx: OrgContext, schedule_id: uuid.UUID) -> ScheduleRead:
    return await _read_one(session, ctx, await _load(session, ctx, schedule_id))


async def list_schedules(
    session: AsyncSession,
    ctx: OrgContext,
    *,
    deployment_id: uuid.UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[ScheduleRead], int]:
    rows, total = await schedule_repo.list_with_deployment(
        session, ctx.org_id, deployment_id=deployment_id, limit=limit, offset=offset
    )
    last = await schedule_repo.last_fires(session, ctx.org_id, [row[0].id for row in rows])
    return [_read(s, name, slug, last.get(s.id)) for s, name, slug in rows], total


async def update(
    session: AsyncSession, ctx: OrgContext, schedule_id: uuid.UUID, body: ScheduleUpdate
) -> ScheduleRead:
    schedule = await _load(session, ctx, schedule_id, lock=True)
    changes = body.model_dump(exclude_unset=True)
    when_changed = "cron" in changes or "timezone" in changes
    new_cron = changes.get("cron", schedule.cron)
    new_zone = changes.get("timezone", schedule.timezone)
    if when_changed:
        new_cron = check(new_cron, new_zone)
        changes["cron"] = new_cron
    for field, value in changes.items():
        setattr(schedule, field, value)
    if when_changed and schedule.enabled:
        # A different schedule: the next moment is worked out afresh, from now.
        schedule.next_fire_at = cron.next_after(new_cron, new_zone, datetime.now(UTC))
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="schedule.updated",
        resource_type="schedule",
        resource_id=schedule.id,
        details={"fields": sorted(changes)},  # which fields, never the message itself
    )
    await session.commit()
    return await _read_one(session, ctx, schedule)


async def set_enabled(
    session: AsyncSession, ctx: OrgContext, schedule_id: uuid.UUID, enabled: bool
) -> ScheduleRead:
    schedule = await _load(session, ctx, schedule_id, lock=True)
    if schedule.enabled == enabled:
        return await _read_one(session, ctx, schedule)  # nothing to do, and nothing to audit
    if enabled:
        deployment = await deployment_repo.get(session, ctx.org_id, schedule.deployment_id)
        if deployment is None or deployment.status is DeploymentStatus.RETIRED:
            raise ApiError(409, "deployment_retired", "A retired deployment cannot be scheduled.")
        # Starting again: moments that passed while it was off are not missed, they were not due.
        schedule.next_fire_at = cron.next_after(schedule.cron, schedule.timezone, datetime.now(UTC))
    else:
        schedule.next_fire_at = None
    schedule.enabled = enabled
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="schedule.enabled" if enabled else "schedule.disabled",
        resource_type="schedule",
        resource_id=schedule.id,
    )
    await session.commit()
    return await _read_one(session, ctx, schedule)


async def delete(session: AsyncSession, ctx: OrgContext, schedule_id: uuid.UUID) -> None:
    schedule = await _load(session, ctx, schedule_id, lock=True)
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="schedule.deleted",
        resource_type="schedule",
        resource_id=schedule.id,
        details={"name": schedule.name},
    )
    await session.delete(schedule)
    await session.commit()


async def list_fires(
    session: AsyncSession, ctx: OrgContext, schedule_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[FireRead], int]:
    await _load(session, ctx, schedule_id)
    fires, total = await schedule_repo.list_fires(session, ctx.org_id, schedule_id, limit, offset)
    return [
        FireRead(
            id=f.id,
            scheduled_for=f.scheduled_for,
            outcome=f.outcome,
            reason=f.reason,
            message=f.message,
            run_id=f.run_id,
            recorded_at=f.recorded_at,
        )
        for f in fires
    ], total


async def disable_for_retired_deployment(
    session: AsyncSession, ctx: OrgContext, deployment_id: uuid.UUID
) -> None:
    """A retired deployment can never run again, so its schedules are switched off (no commit)."""
    for schedule_id in await schedule_repo.disable_for_deployment(
        session, ctx.org_id, deployment_id
    ):
        await audit.record(
            session,
            org_id=ctx.org_id,
            actor_id=ctx.user.id,
            action="schedule.disabled",
            resource_type="schedule",
            resource_id=schedule_id,
            details={"reason": "deployment_retired"},
        )
