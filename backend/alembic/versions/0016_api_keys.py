"""api keys: secrets that let a program call an organization's deployments

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-04

Phase 6B.
- api_keys: only a SHA-256 hash of each key is stored. Revoked, never deleted.
- api_key_deployments: the deployments a restricted key may call.
- agent_runs.trigger_ref: what started a run when it was not a person (the API key).
- app_current_api_key_hash(): like the invitation token hash, it lets the holder of a key find that
  one row before anything is known about its organization. The SELECT policy shows a row to its own
  organization or to whoever presents its hash; nothing else is visible without an organization.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

ORG = "app_current_org_id()"


revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "api_keys",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("prefix", sa.String(length=16), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("scopes", sa.ARRAY(sa.String(length=32)), nullable=False),
        sa.Column("all_deployments", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rate_limit_per_minute", sa.Integer(), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("rotated_from_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "scopes <@ ARRAY['runs:create', 'runs:read']::varchar[]",
            name=op.f("ck_api_keys_scopes_known"),
        ),
        sa.CheckConstraint("cardinality(scopes) > 0", name=op.f("ck_api_keys_scopes_not_empty")),
        sa.CheckConstraint(
            "rate_limit_per_minute IS NULL OR rate_limit_per_minute > 0",
            name=op.f("ck_api_keys_rate_limit_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_api_keys_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_api_keys_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["rotated_from_id", "org_id"],
            ["api_keys.id", "api_keys.org_id"],
            name=op.f("fk_api_keys_rotated_from_id_api_keys"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_api_keys")),
        sa.UniqueConstraint("id", "org_id", name="uq_api_keys_id_org_id"),
        sa.UniqueConstraint("key_hash", name="uq_api_keys_key_hash"),
    )
    op.create_index(op.f("ix_api_keys_org_id"), "api_keys", ["org_id"], unique=False)
    op.create_table(
        "api_key_deployments",
        sa.Column("api_key_id", sa.Uuid(), nullable=False),
        sa.Column("deployment_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["api_key_id", "org_id"],
            ["api_keys.id", "api_keys.org_id"],
            name=op.f("fk_api_key_deployments_api_key_id_api_keys"),
        ),
        sa.ForeignKeyConstraint(
            ["deployment_id", "org_id"],
            ["deployments.id", "deployments.org_id"],
            name=op.f("fk_api_key_deployments_deployment_id_deployments"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_api_key_deployments_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_api_key_deployments")),
        sa.UniqueConstraint("api_key_id", "deployment_id", name="uq_api_key_deployments_pair"),
    )
    op.create_index(
        op.f("ix_api_key_deployments_api_key_id"),
        "api_key_deployments",
        ["api_key_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_api_key_deployments_deployment_id"),
        "api_key_deployments",
        ["deployment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_api_key_deployments_org_id"), "api_key_deployments", ["org_id"], unique=False
    )
    op.add_column("agent_runs", sa.Column("trigger_ref", sa.Uuid(), nullable=True))

    op.execute(
        """
        CREATE FUNCTION app_current_api_key_hash() RETURNS text
        LANGUAGE sql STABLE AS
        $$ SELECT NULLIF(current_setting('app.api_key_hash', true), '') $$
        """
    )
    op.execute("ALTER TABLE api_keys ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE api_keys FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY api_keys_select ON api_keys FOR SELECT "
        f"USING (org_id = {ORG} OR key_hash = app_current_api_key_hash())"
    )
    op.execute(f"CREATE POLICY api_keys_insert ON api_keys FOR INSERT WITH CHECK (org_id = {ORG})")
    op.execute(
        f"CREATE POLICY api_keys_update ON api_keys FOR UPDATE "
        f"USING (org_id = {ORG}) WITH CHECK (org_id = {ORG})"
    )
    op.execute("ALTER TABLE api_key_deployments ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE api_key_deployments FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON api_key_deployments FOR ALL "
        f"USING (org_id = {ORG}) WITH CHECK (org_id = {ORG})"
    )
    # Keys are revoked, never deleted; a restricted key's deployments are fixed once it exists.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agent_app') THEN
                GRANT SELECT, INSERT, UPDATE ON api_keys TO agent_app;
                GRANT SELECT, INSERT ON api_key_deployments TO agent_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("api_key_deployments")
    op.drop_table("api_keys")
    op.execute("DROP FUNCTION app_current_api_key_hash()")
    op.drop_column("agent_runs", "trigger_ref")
