"""Queries behind an organization's approval settings: Slack alerts and the separate approver."""

import uuid

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.identity import Organization
from app.models.integrations import ApprovalAlert, Integration

MAX_ERROR_CHARS = 500


async def get_alert(session: AsyncSession, org_id: uuid.UUID) -> tuple[ApprovalAlert, str] | None:
    """The organization's alert and the name of its Slack integration, or None when off."""
    row = (
        await session.execute(
            select(ApprovalAlert, Integration.name)
            .join(Integration, Integration.id == ApprovalAlert.integration_id)
            .where(ApprovalAlert.org_id == org_id)
            .execution_options(populate_existing=True)
        )
    ).first()
    return (row[0], row[1]) if row else None


async def save_alert(
    session: AsyncSession, org_id: uuid.UUID, integration_id: uuid.UUID, channel: str
) -> None:
    """Turn alerts on, or point them somewhere else (which forgets the old place's last result)."""
    values = {"integration_id": integration_id, "channel": channel}
    await session.execute(
        insert(ApprovalAlert)
        .values(org_id=org_id, **values)
        .on_conflict_do_update(
            constraint="uq_approval_alerts_org_id",
            set_={**values, "last_attempt_at": None, "last_error": None, "updated_at": func.now()},
        )
    )


async def delete_alert(session: AsyncSession, org_id: uuid.UUID) -> None:
    await session.execute(delete(ApprovalAlert).where(ApprovalAlert.org_id == org_id))


async def record_result(session: AsyncSession, org_id: uuid.UUID, error: str | None) -> None:
    await session.execute(
        update(ApprovalAlert)
        .where(ApprovalAlert.org_id == org_id)
        .values(last_attempt_at=func.now(), last_error=error[:MAX_ERROR_CHARS] if error else None)
    )


async def separate_approver_required(session: AsyncSession, org_id: uuid.UUID) -> bool:
    return bool(
        await session.scalar(
            select(Organization.require_separate_approver).where(Organization.id == org_id)
        )
    )


async def set_separate_approver(session: AsyncSession, org_id: uuid.UUID, required: bool) -> None:
    await session.execute(
        update(Organization)
        .where(Organization.id == org_id)
        .values(require_separate_approver=required)
    )
