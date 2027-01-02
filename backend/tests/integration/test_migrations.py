from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from alembic import command
from app.models import Base
from tests.integration.conftest import alembic_config

EXPECTED_TABLES = {
    "approval_alerts",
    "webhooks",
    "webhook_events",
    "schedules",
    "schedule_fires",
    "schedule_due",
    "api_keys",
    "api_key_deployments",
    "deployments",
    "deployment_releases",
    "users",
    "deleted_accounts",
    "organizations",
    "organization_members",
    "organization_invitations",
    "tools",
    "agents",
    "agent_versions",
    "agent_tools",
    "integrations",
    "credentials",
    "agent_runs",
    "run_steps",
    "run_events",
    "org_limits",
    "approvals",
    "conversations",
    "messages",
    "usage_records",
    "audit_logs",
}


def test_upgrade_creates_expected_tables(migrated_url: str) -> None:
    engine = create_engine(migrated_url)
    tables = set(inspect(engine).get_table_names()) - {"alembic_version"}
    engine.dispose()
    assert tables == EXPECTED_TABLES


def test_downgrade_removes_everything(migrated_url: str) -> None:
    command.downgrade(alembic_config(migrated_url), "base")
    engine = create_engine(migrated_url)
    tables = set(inspect(engine).get_table_names()) - {"alembic_version"}
    engine.dispose()
    assert tables == set()


def test_upgrade_downgrade_upgrade_is_repeatable(migrated_url: str) -> None:
    cfg = alembic_config(migrated_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_engine(migrated_url)
    tables = set(inspect(engine).get_table_names()) - {"alembic_version"}
    engine.dispose()
    assert tables == EXPECTED_TABLES


def test_models_match_migrations(migrated_url: str) -> None:
    """Fails if someone changes a model without adding a migration."""
    engine = create_engine(migrated_url)
    with engine.connect() as conn:
        context = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(context, Base.metadata)
    engine.dispose()
    assert diff == []


def test_going_back_before_ai_connections_works_with_one_saved(migrated_url: str) -> None:
    """The older schema has no such kind, so the connection goes; its agent's version stays."""
    engine = create_engine(migrated_url)
    with engine.begin() as conn:
        org = conn.execute(
            text("INSERT INTO organizations (name, slug) VALUES ('a', 'acme') RETURNING id")
        ).scalar_one()
        agent = conn.execute(
            text("INSERT INTO agents (org_id, name) VALUES (:o, 'bot') RETURNING id"), {"o": org}
        ).scalar_one()
        connection = conn.execute(
            text(
                "INSERT INTO integrations (org_id, provider, name) "
                "VALUES (:o, 'gemini', 'x') RETURNING id"
            ),
            {"o": org},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO agent_versions (org_id, agent_id, version, system_instructions, "
                "model, uses_connection, connection_id) VALUES (:o, :a, 1, 'x', 'm', true, :c)"
            ),
            {"o": org, "a": agent, "c": connection},
        )
    cfg = alembic_config(migrated_url)
    command.downgrade(cfg, "0020")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM integrations")).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM agent_versions")).scalar_one() == 1
    command.upgrade(cfg, "head")
    engine.dispose()


def test_going_back_before_the_shared_client_moves_no_agent_to_another_key(
    migrated_url: str,
) -> None:
    engine = create_engine(migrated_url)
    with engine.begin() as conn:
        org = conn.execute(
            text("INSERT INTO organizations (name, slug) VALUES ('a', 'acme') RETURNING id")
        ).scalar_one()
        agent = conn.execute(
            text("INSERT INTO agents (org_id, name) VALUES (:o, 'bot') RETURNING id"), {"o": org}
        ).scalar_one()
        connection = conn.execute(
            text(
                "INSERT INTO integrations (org_id, provider, name) "
                "VALUES (:o, 'groq', 'x') RETURNING id"
            ),
            {"o": org},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO agent_versions (org_id, agent_id, version, system_instructions, "
                "provider, model, uses_connection, connection_id) VALUES "
                "(:o, :a, 1, 'x', 'groq', 'm', true, :c), (:o, :a, 2, 'x', 'groq', 'm', false, NULL)"
            ),
            {"o": org, "a": agent, "c": connection},
        )
    cfg = alembic_config(migrated_url)
    command.downgrade(cfg, "0021")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM integrations")).scalar_one() == 0
        rows = conn.execute(
            text("SELECT provider, uses_connection, connection_id FROM agent_versions")
        ).all()
        assert [tuple(row) for row in rows] == [("gemini", True, None)] * 2
    command.upgrade(cfg, "head")
    engine.dispose()
