"""Deployments (Phase 6A): publish an agent version under a stable name, pin it, roll it back.

A deployment runs the version in its newest release. Editing the agent, even making a new current
version, changes nothing for a deployment until someone publishes that version to it, which is
what makes it safe to point unattended triggers (API calls, schedules, webhooks) at a deployment.
"""

import re
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.context import ApiKeyContext, OrgContext
from app.core.errors import ApiError
from app.models.agents import Agent
from app.models.deployments import Deployment
from app.models.enums import DeploymentStatus, ReleaseAction
from app.repositories import agents as agent_repo
from app.repositories import deployments as deployment_repo
from app.schemas.deployment import (
    DeploymentCreate,
    DeploymentRead,
    DeploymentUpdate,
    PublishRequest,
    ReleaseRead,
    RollbackRequest,
)
from app.services import audit
from app.services import schedules as schedule_service
from app.services import webhooks as webhook_service
from app.services.runs import DeploymentTarget

MAX_DEPLOYMENTS_PER_ORG = 100


def _not_found() -> ApiError:
    return ApiError(404, "deployment_not_found", "Deployment not found.")


def slugify(name: str) -> str:
    """A slug from a name: lowercase letters, digits and single hyphens, at most 63 characters."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:63].strip("-")
    return slug or "deployment"


def _read(row: deployment_repo.DeploymentRow) -> DeploymentRead:
    deployment, agent_name, version_id, version, released_at = row
    return DeploymentRead(
        id=deployment.id,
        agent_id=deployment.agent_id,
        agent_name=agent_name,
        slug=deployment.slug,
        name=deployment.name,
        status=deployment.status,
        version_id=version_id,
        version=version,
        released_at=released_at,
        created_at=deployment.created_at,
        updated_at=deployment.updated_at,
    )


async def _read_one(
    session: AsyncSession, ctx: OrgContext, deployment_id: uuid.UUID
) -> DeploymentRead:
    row = await deployment_repo.get_with_current(session, ctx.org_id, deployment_id)
    if row is None:  # pragma: no cover - the caller has just loaded it
        raise _not_found()
    return _read(row)


async def _live_agent(session: AsyncSession, ctx: OrgContext, agent_id: uuid.UUID) -> Agent:
    agent = await agent_repo.get(session, ctx.org_id, agent_id)
    if agent is None:
        raise ApiError(404, "agent_not_found", "Agent not found.")
    return agent


async def _version_of(
    session: AsyncSession, ctx: OrgContext, agent_id: uuid.UUID, version_id: uuid.UUID
) -> int:
    """The version's number, if it is a version of this agent."""
    version = await agent_repo.get_version_by_id(session, ctx.org_id, version_id)
    if version is None or version.agent_id != agent_id:
        raise ApiError(404, "version_not_found", "That version does not belong to this agent.")
    return version.version


async def _locked(session: AsyncSession, ctx: OrgContext, deployment_id: uuid.UUID) -> Deployment:
    deployment = await deployment_repo.get(session, ctx.org_id, deployment_id, lock=True)
    if deployment is None:
        raise _not_found()
    return deployment


def _refuse_if_retired(deployment: Deployment) -> None:
    if deployment.status is DeploymentStatus.RETIRED:
        raise ApiError(409, "deployment_retired", "This deployment has been retired.")


async def create(session: AsyncSession, ctx: OrgContext, body: DeploymentCreate) -> DeploymentRead:
    agent = await _live_agent(session, ctx, body.agent_id)
    version_id = body.version_id or agent.current_version_id
    if version_id is None:
        raise ApiError(409, "agent_has_no_version", "This agent has no version to publish.")
    version_number = await _version_of(session, ctx, agent.id, version_id)
    if await deployment_repo.count(session, ctx.org_id) >= MAX_DEPLOYMENTS_PER_ORG:
        raise ApiError(
            409,
            "deployment_limit_reached",
            f"An organization can have at most {MAX_DEPLOYMENTS_PER_ORG} deployments.",
        )

    deployment = Deployment(
        org_id=ctx.org_id,
        agent_id=agent.id,
        slug=body.slug or slugify(body.name),
        name=body.name,
        status=DeploymentStatus.ACTIVE,
        created_by_id=ctx.user.id,
    )
    try:
        async with session.begin_nested():
            session.add(deployment)
            await session.flush()
    except IntegrityError as exc:
        raise ApiError(
            409,
            "deployment_slug_taken",
            "That slug is already used in this organization (retired deployments keep theirs). "
            "Choose another.",
        ) from exc
    await deployment_repo.add_release(
        session,
        deployment,
        agent_version_id=version_id,
        action=ReleaseAction.PUBLISH,
        note=body.note,
        released_by_id=ctx.user.id,
    )
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="deployment.created",
        resource_type="deployment",
        resource_id=deployment.id,
        details={"slug": deployment.slug, "agent_id": str(agent.id), "version": version_number},
    )
    await session.commit()
    return await _read_one(session, ctx, deployment.id)


async def get(session: AsyncSession, ctx: OrgContext, deployment_id: uuid.UUID) -> DeploymentRead:
    row = await deployment_repo.get_with_current(session, ctx.org_id, deployment_id)
    if row is None:
        raise _not_found()
    return _read(row)


async def list_deployments(
    session: AsyncSession,
    ctx: OrgContext,
    *,
    agent_id: uuid.UUID | None,
    status: DeploymentStatus | None,
    limit: int,
    offset: int,
) -> tuple[list[DeploymentRead], int]:
    rows, total = await deployment_repo.list_with_current(
        session, ctx.org_id, agent_id=agent_id, status=status, limit=limit, offset=offset
    )
    return [_read(row) for row in rows], total


async def rename(
    session: AsyncSession, ctx: OrgContext, deployment_id: uuid.UUID, body: DeploymentUpdate
) -> DeploymentRead:
    deployment = await _locked(session, ctx, deployment_id)
    old = deployment.name
    deployment.name = body.name
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="deployment.updated",
        resource_type="deployment",
        resource_id=deployment.id,
        details={"from": old, "to": body.name},
    )
    await session.commit()
    return await _read_one(session, ctx, deployment_id)


async def publish(
    session: AsyncSession, ctx: OrgContext, deployment_id: uuid.UUID, body: PublishRequest
) -> DeploymentRead:
    """Make the deployment run another version of its agent, from now on."""
    deployment = await _locked(session, ctx, deployment_id)
    _refuse_if_retired(deployment)
    number = await _version_of(session, ctx, deployment.agent_id, body.version_id)
    current = await deployment_repo.current_release(session, ctx.org_id, deployment.id)
    if current is not None and current.agent_version_id == body.version_id:
        raise ApiError(409, "version_already_current", "The deployment already runs that version.")
    release = await deployment_repo.add_release(
        session,
        deployment,
        agent_version_id=body.version_id,
        action=ReleaseAction.PUBLISH,
        note=body.note,
        released_by_id=ctx.user.id,
    )
    await _audit_release(session, ctx, deployment, release.sequence, number, ReleaseAction.PUBLISH)
    await session.commit()
    return await _read_one(session, ctx, deployment_id)


async def rollback(
    session: AsyncSession, ctx: OrgContext, deployment_id: uuid.UUID, body: RollbackRequest
) -> DeploymentRead:
    """Go back to an earlier release by publishing its version again (history is kept)."""
    deployment = await _locked(session, ctx, deployment_id)
    _refuse_if_retired(deployment)
    current = await deployment_repo.current_release(session, ctx.org_id, deployment.id)
    if current is None:  # pragma: no cover - a deployment is created with its first release
        raise ApiError(409, "nothing_to_roll_back", "This deployment has no releases.")

    if body.release_id is not None:
        target = await deployment_repo.get_release(
            session, ctx.org_id, deployment.id, body.release_id
        )
        if target is None:
            raise ApiError(404, "release_not_found", "Release not found.")
    else:
        target = await deployment_repo.release_before(
            session, ctx.org_id, deployment.id, current.sequence
        )
        if target is None:
            raise ApiError(
                409, "nothing_to_roll_back", "This deployment has no earlier release to go back to."
            )
    if target.agent_version_id == current.agent_version_id:
        raise ApiError(409, "version_already_current", "The deployment already runs that version.")

    number = await _version_of(session, ctx, deployment.agent_id, target.agent_version_id)
    note = body.note or f"Rolled back to release {target.sequence} (version {number})."
    release = await deployment_repo.add_release(
        session,
        deployment,
        agent_version_id=target.agent_version_id,
        action=ReleaseAction.ROLLBACK,
        note=note,
        released_by_id=ctx.user.id,
    )
    await _audit_release(session, ctx, deployment, release.sequence, number, ReleaseAction.ROLLBACK)
    await session.commit()
    return await _read_one(session, ctx, deployment_id)


async def _audit_release(
    session: AsyncSession,
    ctx: OrgContext,
    deployment: Deployment,
    sequence: int,
    version: int,
    action: ReleaseAction,
) -> None:
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="deployment.released",
        resource_type="deployment",
        resource_id=deployment.id,
        details={"action": action.value, "release": sequence, "version": version},
    )


async def list_releases(
    session: AsyncSession, ctx: OrgContext, deployment_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[ReleaseRead], int]:
    if await deployment_repo.get(session, ctx.org_id, deployment_id) is None:
        raise _not_found()
    current = await deployment_repo.current_release(session, ctx.org_id, deployment_id)
    rows, total = await deployment_repo.list_releases(
        session, ctx.org_id, deployment_id, limit, offset
    )
    items = [
        ReleaseRead(
            id=release.id,
            sequence=release.sequence,
            action=release.action,
            agent_version_id=release.agent_version_id,
            agent_version=number,
            note=release.note,
            released_by_id=release.released_by_id,
            released_by_name=who,
            released_at=release.released_at,
            is_current=current is not None and release.id == current.id,
        )
        for release, number, who in rows
    ]
    return items, total


_TRANSITIONS: dict[str, tuple[frozenset[DeploymentStatus], DeploymentStatus, str, str]] = {
    "pause": (
        frozenset({DeploymentStatus.ACTIVE}),
        DeploymentStatus.PAUSED,
        "deployment.paused",
        "Only an active deployment can be paused.",
    ),
    "resume": (
        frozenset({DeploymentStatus.PAUSED}),
        DeploymentStatus.ACTIVE,
        "deployment.resumed",
        "Only a paused deployment can be resumed.",
    ),
    "retire": (
        frozenset({DeploymentStatus.ACTIVE, DeploymentStatus.PAUSED}),
        DeploymentStatus.RETIRED,
        "deployment.retired",
        "Only an active or paused deployment can be retired.",
    ),
}


async def change_state(
    session: AsyncSession, ctx: OrgContext, deployment_id: uuid.UUID, change: str
) -> DeploymentRead:
    """Pause (refuse new runs until resumed), resume, or retire (permanent)."""
    allowed_from, to, action, message = _TRANSITIONS[change]
    deployment = await _locked(session, ctx, deployment_id)
    _refuse_if_retired(deployment)
    if deployment.status not in allowed_from:
        raise ApiError(409, "invalid_deployment_state", message)
    deployment.status = to
    if to is DeploymentStatus.RETIRED:
        # A retired deployment can never run again, so nothing is left to schedule on it, and
        # its webhooks are switched off.
        await schedule_service.disable_for_retired_deployment(session, ctx, deployment.id)
        await webhook_service.disable_for_retired_deployment(session, ctx, deployment.id)
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action=action,
        resource_type="deployment",
        resource_id=deployment.id,
        details={"slug": deployment.slug},
    )
    await session.commit()
    return await _read_one(session, ctx, deployment_id)


async def retire_for_deleted_agent(
    session: AsyncSession, ctx: OrgContext, agent_id: uuid.UUID
) -> None:
    """A deleted agent cannot run, so its deployments are retired with it (no commit here)."""
    for deployment_id in await deployment_repo.retire_for_agent(session, ctx.org_id, agent_id):
        await schedule_service.disable_for_retired_deployment(session, ctx, deployment_id)
        await webhook_service.disable_for_retired_deployment(session, ctx, deployment_id)
        await audit.record(
            session,
            org_id=ctx.org_id,
            actor_id=ctx.user.id,
            action="deployment.retired",
            resource_type="deployment",
            resource_id=deployment_id,
            details={"reason": "agent_deleted"},
        )


async def resolve_for_key(session: AsyncSession, key: ApiKeyContext, slug: str) -> Deployment:
    """The deployment an API key is calling by its slug.

    A deployment that does not exist and one the key is not allowed to call look the same (404),
    so a restricted key cannot find out which other deployments exist.
    """
    deployment = await deployment_repo.get_by_slug(session, key.org_id, slug)
    if deployment is None or not key.may_call(deployment.id):
        raise _not_found()
    return deployment


async def resolve_run_target(
    session: AsyncSession, org_id: uuid.UUID, deployment_id: uuid.UUID
) -> DeploymentTarget:
    """What a run through this deployment will run, or why it cannot be started."""
    deployment = await deployment_repo.get(session, org_id, deployment_id)
    if deployment is None:
        raise _not_found()
    if deployment.status is DeploymentStatus.PAUSED:
        raise ApiError(
            409, "deployment_paused", "This deployment is paused. Resume it to start runs."
        )
    _refuse_if_retired(deployment)
    release = await deployment_repo.current_release(session, org_id, deployment.id)
    if release is None:  # pragma: no cover - a deployment is created with its first release
        raise ApiError(409, "deployment_not_published", "This deployment has no release.")
    return DeploymentTarget(
        deployment_id=deployment.id,
        agent_id=deployment.agent_id,
        agent_version_id=release.agent_version_id,
    )
