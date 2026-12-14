import uuid
from typing import Any

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.identity import User
from app.models.usage import AuditLog
from app.repositories.users import shown_name


async def record(
    session: AsyncSession,
    *,
    org_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID | str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Append to the audit log. Runs inside the caller's transaction.

    The person's name is written down with the entry: once they leave the organization the database
    no longer shows who they were, and the log must still say who did it.
    """
    await session.execute(
        insert(AuditLog).values(
            org_id=org_id,
            actor_user_id=actor_id,
            actor_name=(
                select(shown_name()).where(User.id == actor_id).scalar_subquery()
                if actor_id
                else None
            ),
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id else None,
            details=details or {},
        )
    )
