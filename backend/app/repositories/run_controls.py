"""Queries behind an organization's emergency stop (Phase 5E).

The stop is two columns on `organizations` (`runs_stopped_at`, `runs_stopped_by_id`). They are set
and cleared here; cancelling the open runs is `repositories.runs.cancel_all_open`, and the two are
put together, under the organization's run lock, in `services/run_controls.py`.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.identity import Organization, User


@dataclass(frozen=True)
class RunControl:
    stopped_at: datetime | None
    stopped_by_id: uuid.UUID | None
    stopped_by_name: str | None

    @property
    def stopped(self) -> bool:
        return self.stopped_at is not None


async def get(session: AsyncSession, org_id: uuid.UUID) -> RunControl:
    row = (
        await session.execute(
            select(
                Organization.runs_stopped_at,
                Organization.runs_stopped_by_id,
                func.coalesce(User.full_name, User.email),
            )
            .outerjoin(User, User.id == Organization.runs_stopped_by_id)
            .where(Organization.id == org_id)
        )
    ).first()
    if row is None:
        return RunControl(None, None, None)
    return RunControl(row[0], row[1], row[2])


async def is_stopped(session: AsyncSession, org_id: uuid.UUID) -> bool:
    stopped_at = await session.scalar(
        select(Organization.runs_stopped_at).where(Organization.id == org_id)
    )
    return stopped_at is not None


async def set_stopped(session: AsyncSession, org_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    """Mark the organization's runs as stopped. False if they already were."""
    result = await session.execute(
        update(Organization)
        .where(Organization.id == org_id, Organization.runs_stopped_at.is_(None))
        .values(runs_stopped_at=func.now(), runs_stopped_by_id=user_id)
        .returning(Organization.id)
    )
    return result.first() is not None


async def clear_stopped(session: AsyncSession, org_id: uuid.UUID) -> bool:
    """Let the organization start runs again. False if it was not stopped."""
    result = await session.execute(
        update(Organization)
        .where(Organization.id == org_id, Organization.runs_stopped_at.is_not(None))
        .values(runs_stopped_at=None, runs_stopped_by_id=None)
        .returning(Organization.id)
    )
    return result.first() is not None
