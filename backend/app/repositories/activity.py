"""Reads the audit log for the Activity page, a page at a time (see docs/activity.md).

Every function here takes all the ids of a page at once, so a page costs the same few queries
however many rows it has.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agents import Agent, Tool
from app.models.deployments import Deployment
from app.models.enums import ApprovalStatus, RunTrigger
from app.models.identity import User
from app.models.integrations import Integration
from app.models.runs import AgentRun, Approval
from app.models.schedules import Schedule
from app.models.usage import AuditLog
from app.models.webhooks import Webhook
from app.repositories.users import shown_name

Ids = Collection[uuid.UUID]
Names = dict[uuid.UUID, str]

# What an entry can be about, by the resource type the audit log gives it.
_NAMED: dict[str, Any] = {
    "deployment": Deployment,
    "integration": Integration,
    "schedule": Schedule,
    "webhook": Webhook,
}


@dataclass(frozen=True)
class AgentRef:
    name: str
    deleted: bool


@dataclass(frozen=True)
class RunRef:
    agent_id: uuid.UUID
    trigger: RunTrigger


@dataclass(frozen=True)
class ApprovalRef:
    run_id: uuid.UUID
    tool_key: str
    tool_name: str | None
    waiting: bool


async def entries(
    session: AsyncSession,
    org_id: uuid.UUID,
    *,
    prefixes: tuple[str, ...],
    exclude: bool,
    before: tuple[datetime, uuid.UUID] | None,
    limit: int,
) -> list[AuditLog]:
    """Newest first, strictly older than `before`.

    Entries of one transaction share their time, so the id is part of the order and of the
    position. With `prefixes`, only actions that start with one of them (or, with `exclude`, none).
    """
    query = select(AuditLog).where(AuditLog.org_id == org_id)
    if prefixes:
        matches = or_(*(AuditLog.action.startswith(p, autoescape=True) for p in prefixes))
        query = query.where(~matches if exclude else matches)
    if before is not None:
        query = query.where(tuple_(AuditLog.created_at, AuditLog.id) < before)
    rows = await session.scalars(
        query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit)
    )
    return list(rows)


async def people(session: AsyncSession, ids: Ids) -> Names:
    """Only people who are in the organization now: the database shows no others."""
    if not ids:
        return {}
    rows = await session.execute(select(User.id, shown_name()).where(User.id.in_(ids)))
    return {person_id: str(name) for person_id, name in rows}


async def runs(session: AsyncSession, org_id: uuid.UUID, ids: Ids) -> dict[uuid.UUID, RunRef]:
    if not ids:
        return {}
    rows = await session.execute(
        select(AgentRun.id, AgentRun.agent_id, AgentRun.trigger).where(
            AgentRun.org_id == org_id, AgentRun.id.in_(ids)
        )
    )
    return {run_id: RunRef(agent_id, trigger) for run_id, agent_id, trigger in rows}


async def agents(session: AsyncSession, org_id: uuid.UUID, ids: Ids) -> dict[uuid.UUID, AgentRef]:
    """Deleted agents too: their row stays, so what they did keeps its name."""
    if not ids:
        return {}
    rows = await session.execute(
        select(Agent.id, Agent.name, Agent.deleted_at).where(
            Agent.org_id == org_id, Agent.id.in_(ids)
        )
    )
    return {agent_id: AgentRef(name, deleted is not None) for agent_id, name, deleted in rows}


async def named(session: AsyncSession, org_id: uuid.UUID, kind: str, ids: Ids) -> Names:
    model = _NAMED.get(kind)
    if model is None or not ids:
        return {}
    rows = await session.execute(
        select(model.id, model.name).where(model.org_id == org_id, model.id.in_(ids))
    )
    return {thing_id: name for thing_id, name in rows}


async def approvals(
    session: AsyncSession, org_id: uuid.UUID, ids: Ids
) -> dict[uuid.UUID, ApprovalRef]:
    if not ids:
        return {}
    rows = await session.execute(
        select(Approval.id, Approval.run_id, Approval.tool_key, Tool.name, Approval.status)
        .outerjoin(Tool, Tool.key == Approval.tool_key)
        .where(Approval.org_id == org_id, Approval.id.in_(ids))
    )
    return {
        approval_id: ApprovalRef(run_id, key, name, waiting=status is ApprovalStatus.PENDING)
        for approval_id, run_id, key, name, status in rows
    }
