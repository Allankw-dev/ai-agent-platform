"""The organization's emergency stop (Phase 5E).

**Stop all runs** does three things in one transaction, under the same per-organization lock that
run creation takes (see repositories/quotas.lock_org_runs):

1. marks the organization as stopped;
2. cancels every open run (queued, running or waiting for approval), settling their approvals and
   writing each run's last event, exactly as cancelling one run does;
3. writes the audit entries.

Because creating a run takes the same lock before it looks at the mark, a run is either created
before the stop (and the stop sees it and cancels it) or after it (and is refused). Nothing can
slip through between the two. That also makes a check in the worker unnecessary: a stopped
organization has no open runs, so there is nothing to claim, resume or recover. A queued task that
reaches a worker later finds its run cancelled and does nothing, and an approval can no longer be
decided because it was cancelled with its run.

A run that is already executing is told by its cancellation: the engine looks before each model
call and before each tool call. An action that is *in flight* at that moment (an HTTP request or a
Slack message already sent) cannot be recalled; it finishes, and nothing after it starts.

**Resume** only lets the organization start runs again. Runs the stop cancelled stay cancelled.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.context import OrgContext
from app.core.errors import ApiError
from app.models.enums import RunEventType
from app.repositories import approvals as approval_repo
from app.repositories import quotas as quota_repo
from app.repositories import run_controls as control_repo
from app.repositories import run_events
from app.repositories import runs as run_repo
from app.schemas.run_control import RunControlRead, RunStopRead
from app.services import audit

STOPPED_STEP = (
    "Runs were stopped for this organization before anyone decided, so this action was not run."
)
STOPPED_MESSAGE = (
    "Runs are stopped for this organization, so no new run can start. An owner or admin can "
    "resume them under Usage."
)


def read(control: control_repo.RunControl) -> RunControlRead:
    return RunControlRead(
        stopped=control.stopped,
        stopped_at=control.stopped_at,
        stopped_by_id=control.stopped_by_id,
        stopped_by_name=control.stopped_by_name,
    )


async def refuse_if_stopped(session: AsyncSession, org_id: uuid.UUID) -> None:
    """Refuse a new run while the organization is stopped.

    Call it only after taking the organization's run lock (the quota check does), so that it
    cannot interleave with a stop that is happening at the same moment.
    """
    if await control_repo.is_stopped(session, org_id):
        raise ApiError(409, "org_runs_stopped", STOPPED_MESSAGE)


async def get_state(session: AsyncSession, ctx: OrgContext) -> RunControlRead:
    return read(await control_repo.get(session, ctx.org_id))


async def stop_all(session: AsyncSession, ctx: OrgContext) -> RunStopRead:
    """Stop the organization's runs. Safe to repeat: stopping twice cancels nothing new."""
    await quota_repo.lock_org_runs(session, ctx.org_id)
    newly_stopped = await control_repo.set_stopped(session, ctx.org_id, ctx.user.id)
    run_ids = sorted(await run_repo.cancel_all_open(session, ctx.org_id))

    for run_id in run_ids:
        # Nobody should be asked to approve an action of a run that no longer exists.
        for approval_id in await approval_repo.cancel_for_run(session, ctx.org_id, run_id):
            await audit.record(
                session,
                org_id=ctx.org_id,
                actor_id=ctx.user.id,
                action="approval.cancelled",
                resource_type="approval",
                resource_id=approval_id,
                details={"run_id": str(run_id), "reason": "emergency_stop"},
            )
    await run_repo.end_awaiting_steps(session, run_ids, STOPPED_STEP)
    for run_id in run_ids:
        await run_events.emit(session, run_id, RunEventType.CANCELLED)  # always the last event
        await audit.record(
            session,
            org_id=ctx.org_id,
            actor_id=ctx.user.id,
            action="run.cancelled",
            resource_type="run",
            resource_id=run_id,
            details={"reason": "emergency_stop"},
        )
    if newly_stopped:
        await audit.record(
            session,
            org_id=ctx.org_id,
            actor_id=ctx.user.id,
            action="org.runs_stopped",
            resource_type="organization",
            resource_id=ctx.org_id,
            details={"cancelled_runs": len(run_ids)},
        )
    await session.commit()
    control = await control_repo.get(session, ctx.org_id)
    return RunStopRead(**read(control).model_dump(), cancelled_runs=len(run_ids))


async def resume(session: AsyncSession, ctx: OrgContext) -> RunControlRead:
    """Let the organization start runs again. Runs the stop cancelled are not brought back."""
    if await control_repo.clear_stopped(session, ctx.org_id):
        await audit.record(
            session,
            org_id=ctx.org_id,
            actor_id=ctx.user.id,
            action="org.runs_resumed",
            resource_type="organization",
            resource_id=ctx.org_id,
        )
    await session.commit()
    return read(await control_repo.get(session, ctx.org_id))
