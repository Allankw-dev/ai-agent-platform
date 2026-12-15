"""A request must never wait for a second connection from the pool its own connection came from.

Found by the load test: reads that tidy up first (expired approvals, runs whose worker is gone)
took a second connection from the request pool while holding the first. Once every connection was
held by such a request, each waited for another until the pool timed out, and the API answered
500 to everyone. A pool of one connection shows it at once.
"""

from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.session import get_session
from app.main import app
from tests.integration.engine_helpers import OWNER, Workspace


@pytest.fixture
async def one_connection(runtime_url: str) -> AsyncIterator[None]:
    """Requests get their session from a pool that holds exactly one connection."""
    tiny = create_async_engine(runtime_url, pool_size=1, max_overflow=0, pool_timeout=3)
    maker = async_sessionmaker(tiny, expire_on_commit=False)

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with maker() as session:
            yield session

    previous = app.dependency_overrides[get_session]
    app.dependency_overrides[get_session] = session_override
    yield
    app.dependency_overrides[get_session] = previous
    await tiny.dispose()


@pytest.mark.parametrize(
    "path",
    ["/runs", "/approvals?status=pending", "/usage?days=1"],
)
async def test_tidying_reads_need_one_connection(
    workspace: Workspace, one_connection: None, path: str
) -> None:
    response = await workspace.api.get(OWNER, f"/api/v1/organizations/{workspace.org_id}{path}")
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    "path",
    ["/runs", "/approvals?status=pending", "/usage?days=1"],
)
async def test_reads_with_nothing_to_tidy_open_no_second_connection(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    """Tidying is nearly always a no-op: finding that out must not cost a connection of its own."""
    import app.services.approvals as approval_service
    import app.services.runs as run_service
    from app.db.session import side_sessions

    opened: list[str] = []

    def counting(session: AsyncSession) -> async_sessionmaker[AsyncSession]:
        opened.append(path)
        return side_sessions(session)

    monkeypatch.setattr(approval_service, "side_sessions", counting)
    monkeypatch.setattr(run_service, "side_sessions", counting)

    response = await workspace.api.get(OWNER, f"/api/v1/organizations/{workspace.org_id}{path}")
    assert response.status_code == 200, response.text
    assert opened == []
