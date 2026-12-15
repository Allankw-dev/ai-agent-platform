"""The request pool keeps its connections open instead of reconnecting under load.

SQLAlchemy closes every connection above `pool_size` when it is returned. With the default of 5,
a busy API process opened and closed connections all the time, which cost CPU on both sides.
"""

from collections.abc import Iterator

import pytest
from sqlalchemy.pool import QueuePool

from app.core.config import get_settings
from app.db.session import get_engine


@pytest.fixture
def fresh_engine() -> Iterator[None]:
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield
    get_settings.cache_clear()
    get_engine.cache_clear()


def test_the_pool_size_comes_from_settings(
    monkeypatch: pytest.MonkeyPatch, fresh_engine: None
) -> None:
    monkeypatch.setenv("DB_POOL_SIZE", "12")
    monkeypatch.setenv("DB_MAX_OVERFLOW", "3")
    pool = get_engine().pool
    assert isinstance(pool, QueuePool)
    assert pool.size() == 12
    assert pool._max_overflow == 3


def test_by_default_a_busy_process_keeps_more_than_five(fresh_engine: None) -> None:
    pool = get_engine().pool
    assert isinstance(pool, QueuePool)
    assert pool.size() >= 10


async def test_a_task_reuses_its_connections() -> None:
    """A worker task records every step in a short session of its own. Each one used to open a new
    connection (a new database process and a slow password check), which cost the database more
    CPU under load than all its queries together."""
    from app.db.session import side_sessions, standalone_sessionmaker

    async with standalone_sessionmaker() as maker:
        engine = maker.kw["bind"]
        assert isinstance(engine.pool, QueuePool)
        # Its pool never makes anyone wait, so tidying work may share it instead of a second pool.
        assert side_sessions(maker()).kw["bind"] is engine
