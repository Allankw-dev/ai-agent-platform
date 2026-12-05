import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response

from app.api.context import OrgContext
from app.api.deps import RunDispatcher, SessionDep, require
from app.core.permissions import Permission
from app.models.enums import DeploymentStatus
from app.schemas.common import Page
from app.schemas.deployment import (
    DeploymentCreate,
    DeploymentRead,
    DeploymentUpdate,
    PublishRequest,
    ReleaseRead,
    RollbackRequest,
)
from app.schemas.run import RunCreate, RunRead
from app.services import deployments as deployment_service
from app.services import runs as run_service

router = APIRouter(prefix="/organizations/{org_id}/deployments", tags=["deployments"])

CanView = Annotated[OrgContext, Depends(require(Permission.DEPLOYMENTS_VIEW))]
CanManage = Annotated[OrgContext, Depends(require(Permission.DEPLOYMENTS_MANAGE))]
CanRun = Annotated[OrgContext, Depends(require(Permission.RUNS_CREATE))]

LimitQuery = Annotated[int, Query(ge=1, le=100)]
OffsetQuery = Annotated[int, Query(ge=0)]


@router.post("", response_model=DeploymentRead, status_code=201)
async def create_deployment(
    body: DeploymentCreate, ctx: CanManage, session: SessionDep
) -> DeploymentRead:
    """Publish a version of an agent (its current one by default) under a stable name."""
    return await deployment_service.create(session, ctx, body)


@router.get("", response_model=Page[DeploymentRead])
async def list_deployments(
    ctx: CanView,
    session: SessionDep,
    agent_id: uuid.UUID | None = None,
    status: DeploymentStatus | None = None,
    limit: LimitQuery = 50,
    offset: OffsetQuery = 0,
) -> Page[DeploymentRead]:
    items, total = await deployment_service.list_deployments(
        session, ctx, agent_id=agent_id, status=status, limit=limit, offset=offset
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{deployment_id}", response_model=DeploymentRead)
async def get_deployment(
    deployment_id: uuid.UUID, ctx: CanView, session: SessionDep
) -> DeploymentRead:
    return await deployment_service.get(session, ctx, deployment_id)


@router.patch("/{deployment_id}", response_model=DeploymentRead)
async def rename_deployment(
    deployment_id: uuid.UUID, body: DeploymentUpdate, ctx: CanManage, session: SessionDep
) -> DeploymentRead:
    return await deployment_service.rename(session, ctx, deployment_id, body)


@router.get("/{deployment_id}/releases", response_model=Page[ReleaseRead])
async def list_releases(
    deployment_id: uuid.UUID,
    ctx: CanView,
    session: SessionDep,
    limit: LimitQuery = 50,
    offset: OffsetQuery = 0,
) -> Page[ReleaseRead]:
    """Every publishing of a version, newest first. The history is never rewritten."""
    items, total = await deployment_service.list_releases(
        session, ctx, deployment_id, limit, offset
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.post("/{deployment_id}/releases", response_model=DeploymentRead, status_code=201)
async def publish_version(
    deployment_id: uuid.UUID, body: PublishRequest, ctx: CanManage, session: SessionDep
) -> DeploymentRead:
    """Make the deployment run another version of its agent, from now on."""
    return await deployment_service.publish(session, ctx, deployment_id, body)


@router.post("/{deployment_id}/rollback", response_model=DeploymentRead)
async def roll_back(
    deployment_id: uuid.UUID, body: RollbackRequest, ctx: CanManage, session: SessionDep
) -> DeploymentRead:
    """Go back to an earlier release (the previous one by default). Adds a release."""
    return await deployment_service.rollback(session, ctx, deployment_id, body)


@router.post("/{deployment_id}/pause", response_model=DeploymentRead)
async def pause(deployment_id: uuid.UUID, ctx: CanManage, session: SessionDep) -> DeploymentRead:
    """Refuse new runs from every trigger until the deployment is resumed."""
    return await deployment_service.change_state(session, ctx, deployment_id, "pause")


@router.post("/{deployment_id}/resume", response_model=DeploymentRead)
async def resume(deployment_id: uuid.UUID, ctx: CanManage, session: SessionDep) -> DeploymentRead:
    return await deployment_service.change_state(session, ctx, deployment_id, "resume")


@router.post("/{deployment_id}/retire", response_model=DeploymentRead)
async def retire(deployment_id: uuid.UUID, ctx: CanManage, session: SessionDep) -> DeploymentRead:
    """Permanently stop the deployment. Its slug stays reserved."""
    return await deployment_service.change_state(session, ctx, deployment_id, "retire")


@router.post("/{deployment_id}/runs", response_model=RunRead, status_code=201)
async def create_run(
    deployment_id: uuid.UUID,
    body: RunCreate,
    ctx: CanRun,
    session: SessionDep,
    dispatch: RunDispatcher,
    response: Response,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> RunRead:
    """Queue a run of the version this deployment currently runs.

    Send an `Idempotency-Key` header to make retries safe: the same key returns the original run
    (200) instead of starting another.
    """
    target = await deployment_service.resolve_run_target(session, ctx.org_id, deployment_id)
    run, created = await run_service.create_run(
        session, ctx, target.agent_id, body, idempotency_key, dispatch, deployment=target
    )
    if not created:
        response.status_code = 200
    return run
