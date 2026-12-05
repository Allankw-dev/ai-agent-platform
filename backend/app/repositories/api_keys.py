import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.api_keys import ApiKey, ApiKeyDeployment
from app.models.identity import User

# last_used_at is only rewritten when it is older than this, so a busy key does not turn every
# request into a write.
TOUCH_EVERY = timedelta(minutes=1)


async def add(session: AsyncSession, key: ApiKey, deployment_ids: list[uuid.UUID]) -> None:
    session.add(key)
    await session.flush()
    for deployment_id in deployment_ids:
        session.add(
            ApiKeyDeployment(org_id=key.org_id, api_key_id=key.id, deployment_id=deployment_id)
        )
    await session.flush()


async def get(session: AsyncSession, org_id: uuid.UUID, key_id: uuid.UUID) -> ApiKey | None:
    return await session.scalar(select(ApiKey).where(ApiKey.org_id == org_id, ApiKey.id == key_id))


async def get_by_hash(session: AsyncSession, key_hash: str) -> ApiKey | None:
    """Find a key by the hash of what a caller presented.

    Works before any organization is known, because the session carries the hash in its tenant
    context and the row level security policy shows that one row to whoever holds it.
    """
    return await session.scalar(select(ApiKey).where(ApiKey.key_hash == key_hash))


async def list_with_creator(
    session: AsyncSession, org_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[tuple[ApiKey, str | None]], int]:
    base = (
        select(ApiKey, func.coalesce(User.full_name, User.email))
        .outerjoin(User, User.id == ApiKey.created_by_id)
        .where(ApiKey.org_id == org_id)
    )
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = (
        await session.execute(
            base.order_by(ApiKey.created_at.desc(), ApiKey.id).limit(limit).offset(offset)
        )
    ).all()
    return [(row[0], row[1]) for row in rows], int(total or 0)


async def creator_name(session: AsyncSession, key: ApiKey) -> str | None:
    if key.created_by_id is None:
        return None
    return await session.scalar(
        select(func.coalesce(User.full_name, User.email)).where(User.id == key.created_by_id)
    )


async def deployment_ids_of(
    session: AsyncSession, org_id: uuid.UUID, key_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[uuid.UUID]]:
    found: dict[uuid.UUID, list[uuid.UUID]] = {key_id: [] for key_id in key_ids}
    if not key_ids:
        return found
    rows = await session.execute(
        select(ApiKeyDeployment.api_key_id, ApiKeyDeployment.deployment_id)
        .where(ApiKeyDeployment.org_id == org_id, ApiKeyDeployment.api_key_id.in_(key_ids))
        .order_by(ApiKeyDeployment.deployment_id)
    )
    for key_id, deployment_id in rows:
        found[key_id].append(deployment_id)
    return found


async def count_active(session: AsyncSession, org_id: uuid.UUID) -> int:
    total = await session.scalar(
        select(func.count())
        .select_from(ApiKey)
        .where(ApiKey.org_id == org_id, ApiKey.revoked_at.is_(None))
    )
    return int(total or 0)


async def revoke(session: AsyncSession, org_id: uuid.UUID, key_id: uuid.UUID) -> bool:
    """Revoke a key. False if it was already revoked."""
    result = await session.execute(
        update(ApiKey)
        .where(ApiKey.org_id == org_id, ApiKey.id == key_id, ApiKey.revoked_at.is_(None))
        .values(revoked_at=func.now())
        .returning(ApiKey.id)
    )
    return result.first() is not None


async def touch(session: AsyncSession, org_id: uuid.UUID, key_id: uuid.UUID) -> None:
    """Record that the key was just used, at most once a minute."""
    await session.execute(
        update(ApiKey)
        .where(
            ApiKey.org_id == org_id,
            ApiKey.id == key_id,
            (ApiKey.last_used_at.is_(None))
            | (ApiKey.last_used_at < datetime.now(UTC) - TOUCH_EVERY),
        )
        .values(last_used_at=func.now())
    )
