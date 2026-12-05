"""The public API: programs calling a deployment with an API key (Phase 6B).

Authenticated by `Authorization: Bearer apk_...`, not by a signed-in person. Each call is scoped to
the key's organization, and a restricted key can only reach the deployments it was given.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.responses import StreamingResponse

from app.api.api_key_auth import require_scope
from app.api.context import ApiKeyContext
from app.api.deps import RunDispatcher, SessionDep
from app.api.streaming import sse_response
from app.core.errors import ApiError
from app.models.enums import ApiKeyScope, RunTrigger
from app.schemas.api_key import AcceptedRun, ApiRunCreate
from app.schemas.run import RunCreate, RunEventList, RunRead
from app.services import deployments as deployment_service
from app.services import run_events as event_service
from app.services import runs as run_service

router = APIRouter(prefix="/deployments/{slug}", tags=["deployment API"])

CanCreate = Annotated[ApiKeyContext, Depends(require_scope(ApiKeyScope.RUNS_CREATE))]
CanRead = Annotated[ApiKeyContext, Depends(require_scope(ApiKeyScope.RUNS_READ))]

MAX_CLIENT_IDEMPOTENCY_KEY = 128


def _accepted(run: RunRead, slug: str) -> AcceptedRun:
    base = f"/api/v1/deployments/{slug}/runs/{run.id}"
    return AcceptedRun(
        id=run.id,
        status=run.status.value,
        created_at=run.created_at,
        links={"run": base, "events": f"{base}/events", "stream": f"{base}/events/stream"},
    )


@router.post("/runs", response_model=AcceptedRun, status_code=202)
async def start_run(
    slug: str,
    body: ApiRunCreate,
    key: CanCreate,
    session: SessionDep,
    dispatch: RunDispatcher,
    response: Response,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> AcceptedRun:
    """Queue a run of the version this deployment runs now. Answers `202` straight away.

    Follow the links in the answer to read the run or stream its events. Send an
    `Idempotency-Key` header (up to 128 characters) so a retry cannot start a second run: the same
    key returns the original run with `200`. Keys are private to each API key.
    """
    deployment = await deployment_service.resolve_for_key(session, key, slug)
    target = await deployment_service.resolve_run_target(session, key.org_id, deployment.id)
    namespaced = None
    if idempotency_key is not None:
        if not 0 < len(idempotency_key) <= MAX_CLIENT_IDEMPOTENCY_KEY:
            raise ApiError(422, "invalid_idempotency_key", "The Idempotency-Key header is invalid.")
        # Private to this API key: another key sending the same text cannot find, or be handed,
        # this key's run.
        namespaced = f"{key.key_id}:{idempotency_key}"
    run, created = await run_service.create_run(
        session,
        key,
        target.agent_id,
        RunCreate(message=body.message),
        namespaced,
        dispatch,
        deployment=target,
        trigger=RunTrigger.API,
        trigger_ref=key.key_id,
    )
    if not created:
        response.status_code = 200
    return _accepted(run, slug)


@router.get("/runs/{run_id}", response_model=RunRead)
async def get_run(slug: str, run_id: uuid.UUID, key: CanRead, session: SessionDep) -> RunRead:
    """The run: its status, and its output once it has finished."""
    deployment = await deployment_service.resolve_for_key(session, key, slug)
    return await run_service.get_run_of_deployment(session, key, deployment.id, run_id)


@router.get("/runs/{run_id}/events", response_model=RunEventList)
async def list_run_events(
    slug: str,
    run_id: uuid.UUID,
    key: CanRead,
    session: SessionDep,
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> RunEventList:
    """What happened to the run, oldest first. Pass the last `seq` you saw as `after` to page on."""
    deployment = await deployment_service.resolve_for_key(session, key, slug)
    await run_service.require_run_of_deployment(session, key, deployment.id, run_id)
    return RunEventList(items=await event_service.list_events(session, key, run_id, after, limit))


@router.get("/runs/{run_id}/events/stream")
async def stream_run_events(
    slug: str,
    run_id: uuid.UUID,
    key: CanRead,
    session: SessionDep,
    after: Annotated[int, Query(ge=0)] = 0,
    last_event_id: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    """Live events of the run as server-sent events. Reconnect with `after` or `Last-Event-ID`."""
    deployment = await deployment_service.resolve_for_key(session, key, slug)
    await run_service.require_run_of_deployment(session, key, deployment.id, run_id)
    return await sse_response(session, key.org_id, run_id, after, last_event_id)
