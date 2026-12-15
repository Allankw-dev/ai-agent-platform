from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from weakref import WeakKeyDictionary, WeakSet

from sqlalchemy import Engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

import app.db.tenancy  # noqa: F401  (registers the Row Level Security context listener)
from app.core.config import get_settings
from app.core.observability import instrument_engine


@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    engine = create_async_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
    )
    instrument_engine(engine)  # no-op unless tracing is on
    return engine


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


# Short work of its own during a request (tidying up before a read, noting an API key's use) takes
# a connection from a separate pool. A request that already holds a connection must never wait for
# a second one from the same pool: once every connection is held that way, nobody gets one back.
SIDE_POOL_SIZE = 3
SIDE_POOL_OVERFLOW = 7
_side_engines: "WeakKeyDictionary[Engine, AsyncEngine]" = WeakKeyDictionary()
# Engines whose pool opens another connection rather than make anyone wait (the workers' own).
_never_wait: "WeakSet[Engine]" = WeakSet()


def side_sessions(session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    """Sessions for a short transaction of their own, beside the request's session."""
    engine = session.bind
    if not isinstance(engine, AsyncEngine):  # pragma: no cover - sessions here bind an engine
        raise TypeError("side_sessions needs a session bound to an engine")
    if isinstance(engine.pool, NullPool) or engine.sync_engine in _never_wait:  # nothing to wait on
        return async_sessionmaker(engine, expire_on_commit=False)
    side = _side_engines.get(engine.sync_engine)
    if side is None:
        side = create_async_engine(
            engine.url,
            pool_size=SIDE_POOL_SIZE,
            max_overflow=SIDE_POOL_OVERFLOW,
            pool_pre_ping=True,
        )
        instrument_engine(side)  # no-op unless tracing is on
        _side_engines[engine.sync_engine] = side
    return async_sessionmaker(side, expire_on_commit=False)


async def dispose_side_engines() -> None:
    for side in list(_side_engines.values()):
        await side.dispose()
    _side_engines.clear()


TASK_POOL_SIZE = 2


@asynccontextmanager
async def standalone_sessionmaker() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """A private engine for code that runs outside the API process (Celery tasks).

    Each task runs in its own event loop, and a pooled async connection cannot be shared across
    loops, so a task gets its own engine and disposes of it when done. It keeps a couple of
    connections for the task's many short sessions (opening one costs the database a new process
    and a password check), and opens more rather than make the task wait (no overflow limit).
    """
    engine = create_async_engine(
        get_settings().database_url, pool_size=TASK_POOL_SIZE, max_overflow=-1
    )
    _never_wait.add(engine.sync_engine)
    instrument_engine(engine)  # no-op unless tracing is on
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()
