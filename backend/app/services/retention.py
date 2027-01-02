"""Records that are kept for a while and then removed (see docs/auth.md, "Deleting an account").

A deleted organization's activity goes 12 months after the deletion; a deleted account's marker
after 30 days. The worker runs this every hour; it is safe to repeat or overlap.
"""

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import accounts
from app.repositories.accounts import Purged

log = structlog.get_logger()


async def purge_expired(session: AsyncSession) -> Purged:
    purged = await accounts.purge_expired(session)
    await session.commit()
    if purged.audit_entries or purged.deleted_accounts:
        log.info(
            "retention.purged",
            audit_entries=purged.audit_entries,
            deleted_accounts=purged.deleted_accounts,
        )
    return purged
