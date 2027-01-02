"""Records kept for a while and then removed (app/services/retention.py).

A deleted organization's activity is kept for 12 months after its deletion, so what happened can
still be looked into, and then removed. A deleted account's marker, which only stops a sign-in
token that is still valid from bringing the account back, goes after 30 days.
"""

import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.services import retention


@pytest.fixture
async def runtime_session(runtime_url: str) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(runtime_url)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        yield session
    await engine.dispose()


def _deleted_org(engine: Engine, months_ago: int) -> uuid.UUID:
    org = uuid.uuid4()
    with engine.begin() as conn:
        for action, age in (
            ("agent.created", months_ago + 3),
            ("organization.deleted", months_ago),
        ):
            conn.execute(
                text(
                    "INSERT INTO audit_logs (org_id, action, resource_type, details, created_at) "
                    "VALUES (:o, :a, 'organization', '{}', now() - make_interval(months => :m))"
                ),
                {"o": org, "a": action, "m": age},
            )
    return org


def _entries(engine: Engine, org: uuid.UUID) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                text("SELECT count(*) FROM audit_logs WHERE org_id = :o"), {"o": org}
            ).scalar_one()
        )


async def test_a_deleted_organizations_activity_goes_after_twelve_months(
    engine: Engine, runtime_session: AsyncSession
) -> None:
    old = _deleted_org(engine, months_ago=13)
    recent = _deleted_org(engine, months_ago=11)

    removed = await retention.purge_expired(runtime_session)

    assert removed.audit_entries == 2
    assert _entries(engine, old) == 0
    assert _entries(engine, recent) == 2


async def test_a_living_organizations_activity_is_kept(
    engine: Engine, runtime_session: AsyncSession
) -> None:
    with engine.begin() as conn:
        org = conn.execute(
            text("INSERT INTO organizations (name, slug) VALUES ('Shamba', 'shamba') RETURNING id")
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO audit_logs (org_id, action, resource_type, details, created_at) "
                "VALUES (:o, 'agent.created', 'agent', '{}', now() - interval '3 years')"
            ),
            {"o": org},
        )

    await retention.purge_expired(runtime_session)

    assert _entries(engine, org) == 1


async def test_deleted_account_markers_go_after_thirty_days(
    engine: Engine, runtime_session: AsyncSession
) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO deleted_accounts (user_id, deleted_at) VALUES "
                "(gen_random_uuid(), now() - interval '31 days'), "
                "(gen_random_uuid(), now() - interval '29 days')"
            )
        )

    removed = await retention.purge_expired(runtime_session)

    assert removed.deleted_accounts == 1
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM deleted_accounts")).scalar_one() == 1
