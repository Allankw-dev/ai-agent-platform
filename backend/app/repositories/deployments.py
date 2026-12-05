import uuid
from datetime import datetime

from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agents import Agent, AgentVersion
from app.models.deployments import Deployment, DeploymentRelease
from app.models.enums import DeploymentStatus, ReleaseAction
from app.models.identity import User


async def get(
    session: AsyncSession, org_id: uuid.UUID, deployment_id: uuid.UUID, *, lock: bool = False
) -> Deployment | None:
    """`lock` serializes concurrent changes to one deployment (releases, state changes)."""
    statement = select(Deployment).where(
        Deployment.org_id == org_id, Deployment.id == deployment_id
    )
    if lock:
        statement = statement.with_for_update()
    return await session.scalar(statement)


async def get_by_slug(session: AsyncSession, org_id: uuid.UUID, slug: str) -> Deployment | None:
    return await session.scalar(
        select(Deployment).where(Deployment.org_id == org_id, Deployment.slug == slug)
    )


async def count(session: AsyncSession, org_id: uuid.UUID) -> int:
    total = await session.scalar(
        select(func.count()).select_from(Deployment).where(Deployment.org_id == org_id)
    )
    return int(total or 0)


async def current_release(
    session: AsyncSession, org_id: uuid.UUID, deployment_id: uuid.UUID
) -> DeploymentRelease | None:
    """The release the deployment runs: the one with the highest sequence."""
    return await session.scalar(
        select(DeploymentRelease)
        .where(DeploymentRelease.org_id == org_id, DeploymentRelease.deployment_id == deployment_id)
        .order_by(DeploymentRelease.sequence.desc())
        .limit(1)
    )


async def get_release(
    session: AsyncSession, org_id: uuid.UUID, deployment_id: uuid.UUID, release_id: uuid.UUID
) -> DeploymentRelease | None:
    return await session.scalar(
        select(DeploymentRelease).where(
            DeploymentRelease.org_id == org_id,
            DeploymentRelease.deployment_id == deployment_id,
            DeploymentRelease.id == release_id,
        )
    )


async def release_before(
    session: AsyncSession, org_id: uuid.UUID, deployment_id: uuid.UUID, sequence: int
) -> DeploymentRelease | None:
    """The newest release older than `sequence` (what a plain rollback goes back to)."""
    return await session.scalar(
        select(DeploymentRelease)
        .where(
            DeploymentRelease.org_id == org_id,
            DeploymentRelease.deployment_id == deployment_id,
            DeploymentRelease.sequence < sequence,
        )
        .order_by(DeploymentRelease.sequence.desc())
        .limit(1)
    )


async def add_release(
    session: AsyncSession,
    deployment: Deployment,
    *,
    agent_version_id: uuid.UUID,
    action: ReleaseAction,
    note: str | None,
    released_by_id: uuid.UUID,
) -> DeploymentRelease:
    """Append a release. The caller holds the deployment's row lock, so sequences cannot collide."""
    latest = await session.scalar(
        select(func.max(DeploymentRelease.sequence)).where(
            DeploymentRelease.org_id == deployment.org_id,
            DeploymentRelease.deployment_id == deployment.id,
        )
    )
    release = DeploymentRelease(
        org_id=deployment.org_id,
        deployment_id=deployment.id,
        agent_version_id=agent_version_id,
        sequence=int(latest or 0) + 1,
        action=action,
        note=note,
        released_by_id=released_by_id,
    )
    session.add(release)
    await session.flush()
    return release


# A deployment with the newest release's version, for lists and detail pages.
_LATEST = (
    select(
        DeploymentRelease.deployment_id.label("deployment_id"),
        func.max(DeploymentRelease.sequence).label("sequence"),
    )
    .group_by(DeploymentRelease.deployment_id)
    .subquery()
)


def _with_current() -> Select[Deployment, str, uuid.UUID, int, datetime]:
    return (
        select(
            Deployment,
            Agent.name,
            DeploymentRelease.agent_version_id,
            AgentVersion.version,
            DeploymentRelease.released_at,
        )
        .join(Agent, (Agent.id == Deployment.agent_id) & (Agent.org_id == Deployment.org_id))
        .join(_LATEST, _LATEST.c.deployment_id == Deployment.id)
        .join(
            DeploymentRelease,
            (DeploymentRelease.deployment_id == Deployment.id)
            & (DeploymentRelease.sequence == _LATEST.c.sequence),
        )
        .join(AgentVersion, AgentVersion.id == DeploymentRelease.agent_version_id)
    )


type DeploymentRow = tuple[Deployment, str, uuid.UUID, int, datetime]


async def get_with_current(
    session: AsyncSession, org_id: uuid.UUID, deployment_id: uuid.UUID
) -> DeploymentRow | None:
    row = (
        await session.execute(
            _with_current().where(Deployment.org_id == org_id, Deployment.id == deployment_id)
        )
    ).first()
    return None if row is None else (row[0], row[1], row[2], row[3], row[4])


async def list_with_current(
    session: AsyncSession,
    org_id: uuid.UUID,
    *,
    agent_id: uuid.UUID | None,
    status: DeploymentStatus | None,
    limit: int,
    offset: int,
) -> tuple[list[DeploymentRow], int]:
    base = _with_current().where(Deployment.org_id == org_id)
    if agent_id is not None:
        base = base.where(Deployment.agent_id == agent_id)
    if status is not None:
        base = base.where(Deployment.status == status)
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = (
        await session.execute(
            base.order_by(Deployment.created_at.desc(), Deployment.id).limit(limit).offset(offset)
        )
    ).all()
    return [(r[0], r[1], r[2], r[3], r[4]) for r in rows], int(total or 0)


async def list_releases(
    session: AsyncSession,
    org_id: uuid.UUID,
    deployment_id: uuid.UUID,
    limit: int,
    offset: int,
) -> tuple[list[tuple[DeploymentRelease, int, str | None]], int]:
    """Newest first, each with its version number and who released it."""
    base = select(
        DeploymentRelease, AgentVersion.version, func.coalesce(User.full_name, User.email)
    )
    base = (
        base.join(AgentVersion, AgentVersion.id == DeploymentRelease.agent_version_id)
        .outerjoin(User, User.id == DeploymentRelease.released_by_id)
        .where(DeploymentRelease.org_id == org_id, DeploymentRelease.deployment_id == deployment_id)
    )
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = (
        await session.execute(
            base.order_by(DeploymentRelease.sequence.desc()).limit(limit).offset(offset)
        )
    ).all()
    return [(r[0], int(r[1]), r[2]) for r in rows], int(total or 0)


async def retire_for_agent(
    session: AsyncSession, org_id: uuid.UUID, agent_id: uuid.UUID
) -> list[uuid.UUID]:
    """Retire every live deployment of an agent (used when the agent is deleted)."""
    result = await session.execute(
        update(Deployment)
        .where(
            Deployment.org_id == org_id,
            Deployment.agent_id == agent_id,
            Deployment.status != DeploymentStatus.RETIRED,
        )
        .values(status=DeploymentStatus.RETIRED)
        .returning(Deployment.id)
    )
    return [row[0] for row in result]
