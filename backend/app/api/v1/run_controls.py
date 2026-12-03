from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.context import OrgContext
from app.api.deps import SessionDep, require
from app.core.permissions import Permission
from app.schemas.run_control import RunControlRead, RunStopRead
from app.services import run_controls as run_control_service

router = APIRouter(prefix="/organizations/{org_id}/run-controls", tags=["runs"])

CanView = Annotated[OrgContext, Depends(require(Permission.RUNS_VIEW))]
CanStop = Annotated[OrgContext, Depends(require(Permission.RUNS_STOP))]


@router.get("", response_model=RunControlRead)
async def get_run_controls(ctx: CanView, session: SessionDep) -> RunControlRead:
    """Whether this organization's runs are stopped, and by whom."""
    return await run_control_service.get_state(session, ctx)


@router.post("/stop", response_model=RunStopRead)
async def stop_all_runs(ctx: CanStop, session: SessionDep) -> RunStopRead:
    """Emergency stop: cancel every open run (and its approvals) and refuse new ones until resumed.

    Safe to repeat. An action already in flight (a request already sent) cannot be recalled.
    """
    return await run_control_service.stop_all(session, ctx)


@router.post("/resume", response_model=RunControlRead)
async def resume_runs(ctx: CanStop, session: SessionDep) -> RunControlRead:
    """Let the organization start runs again. Cancelled runs stay cancelled."""
    return await run_control_service.resume(session, ctx)
