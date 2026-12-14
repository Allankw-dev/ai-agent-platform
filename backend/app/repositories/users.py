import uuid

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.identity import User


def shown_name() -> ColumnElement[str]:
    """What to call someone where their email address must not appear: their name, or else the part
    of the address before the @."""
    return func.left(func.coalesce(User.full_name, func.split_part(User.email, "@", 1)), 200)


async def get(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await session.get(User, user_id)


async def name_of(session: AsyncSession, user_id: uuid.UUID) -> str | None:
    return await session.scalar(select(shown_name()).where(User.id == user_id))


async def insert_if_absent(session: AsyncSession, user_id: uuid.UUID, email: str) -> None:
    """Race-safe: two simultaneous first requests create exactly one row."""
    statement = (
        insert(User)
        .values(id=user_id, email=email)
        .on_conflict_do_nothing(index_elements=[User.id])
    )
    await session.execute(statement)
