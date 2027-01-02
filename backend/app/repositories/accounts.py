"""A person's own account: the database functions of migration 0025.

The runtime role cannot delete people or change the audit log; these functions do exactly that for
the signed-in person (app.user_id) and no one else.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import exists, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.identity import DeletedAccount, OrganizationMember


async def is_deleted(session: AsyncSession, user_id: uuid.UUID) -> bool:
    return bool(await session.scalar(select(exists().where(DeletedAccount.user_id == user_id))))


async def organizations_of(session: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    rows = await session.scalars(
        select(OrganizationMember.org_id).where(OrganizationMember.user_id == user_id)
    )
    return list(rows)


async def sole_owned_organizations(session: AsyncSession) -> list[str]:
    """Names of the organizations only the signed-in person owns. Locks their memberships until the
    transaction ends, as a member leaving does."""
    rows = await session.execute(text("SELECT name FROM app_sole_owned_orgs()"))
    return [str(name) for (name,) in rows]


async def delete_current_user(session: AsyncSession) -> None:
    await session.execute(text("SELECT app_delete_current_user()"))


@dataclass(frozen=True)
class Purged:
    audit_entries: int
    deleted_accounts: int


async def purge_expired(session: AsyncSession) -> Purged:
    row = (
        await session.execute(text("SELECT audit_entries, markers FROM app_purge_expired()"))
    ).one()
    return Purged(audit_entries=int(row.audit_entries), deleted_accounts=int(row.markers))
