import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.context import OrgContext
from app.api.deps import SessionDep, require
from app.core.permissions import Permission
from app.schemas.common import Page
from app.schemas.schedule import (
    FireRead,
    PreviewRequest,
    ScheduleCreate,
    SchedulePreview,
    ScheduleRead,
    ScheduleUpdate,
)
from app.services import schedules as schedule_service

router = APIRouter(prefix="/organizations/{org_id}/schedules", tags=["schedules"])

CanView = Annotated[OrgContext, Depends(require(Permission.SCHEDULES_VIEW))]
CanManage = Annotated[OrgContext, Depends(require(Permission.SCHEDULES_MANAGE))]

LimitQuery = Annotated[int, Query(ge=1, le=100)]
OffsetQuery = Annotated[int, Query(ge=0)]


@router.get("/preview", response_model=SchedulePreview)
async def preview_schedule(
    ctx: CanView,
    cron: Annotated[str, Query(min_length=1, max_length=100)],
    timezone: Annotated[str, Query(min_length=1, max_length=64)],
    count: Annotated[int, Query(ge=1, le=10)] = 5,
) -> SchedulePreview:
    """The next few moments of a cron expression in a time zone, without saving anything.

    Answers 422 `invalid_schedule` (with the reason) or `schedule_too_frequent`.
    """
    return await schedule_service.preview(PreviewRequest(cron=cron, timezone=timezone, count=count))


@router.post("", response_model=ScheduleRead, status_code=201)
async def create_schedule(
    body: ScheduleCreate, ctx: CanManage, session: SessionDep
) -> ScheduleRead:
    """Run a deployment on a cron schedule, in a time zone."""
    return await schedule_service.create(session, ctx, body)


@router.get("", response_model=Page[ScheduleRead])
async def list_schedules(
    ctx: CanView,
    session: SessionDep,
    deployment_id: uuid.UUID | None = None,
    limit: LimitQuery = 50,
    offset: OffsetQuery = 0,
) -> Page[ScheduleRead]:
    items, total = await schedule_service.list_schedules(
        session, ctx, deployment_id=deployment_id, limit=limit, offset=offset
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{schedule_id}", response_model=ScheduleRead)
async def get_schedule(schedule_id: uuid.UUID, ctx: CanView, session: SessionDep) -> ScheduleRead:
    return await schedule_service.get(session, ctx, schedule_id)


@router.patch("/{schedule_id}", response_model=ScheduleRead)
async def update_schedule(
    schedule_id: uuid.UUID, body: ScheduleUpdate, ctx: CanManage, session: SessionDep
) -> ScheduleRead:
    """Change what it runs, when, or its catch-up policy. Changing the time works out the next
    moment afresh, from now."""
    return await schedule_service.update(session, ctx, schedule_id, body)


@router.post("/{schedule_id}/enable", response_model=ScheduleRead)
async def enable_schedule(
    schedule_id: uuid.UUID, ctx: CanManage, session: SessionDep
) -> ScheduleRead:
    """Start running again. Moments that passed while it was off are not counted as missed."""
    return await schedule_service.set_enabled(session, ctx, schedule_id, True)


@router.post("/{schedule_id}/disable", response_model=ScheduleRead)
async def disable_schedule(
    schedule_id: uuid.UUID, ctx: CanManage, session: SessionDep
) -> ScheduleRead:
    return await schedule_service.set_enabled(session, ctx, schedule_id, False)


@router.delete("/{schedule_id}", status_code=204)
async def delete_schedule(schedule_id: uuid.UUID, ctx: CanManage, session: SessionDep) -> Response:
    """Delete the schedule and its history. Runs it already started are kept."""
    await schedule_service.delete(session, ctx, schedule_id)
    return Response(status_code=204)


@router.get("/{schedule_id}/fires", response_model=Page[FireRead])
async def list_fires(
    schedule_id: uuid.UUID,
    ctx: CanView,
    session: SessionDep,
    limit: LimitQuery = 50,
    offset: OffsetQuery = 0,
) -> Page[FireRead]:
    """What happened at each moment, newest first: started, missed, skipped (and why) or failed."""
    items, total = await schedule_service.list_fires(session, ctx, schedule_id, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)
