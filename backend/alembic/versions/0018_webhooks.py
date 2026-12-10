"""webhooks: signed events from outside start a run of a deployment

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-10

Phase 6D (webhooks).
- webhooks: the public address's id, the deployment it runs, its fixed instruction and its signing
  secret (encrypted with the credential vault, never hashed: a signature can only be checked with
  the secret itself).
- webhook_events: the events that started a run, unique per (webhook, event id). Kept for a few days.
- app_current_webhook_id(): like the API key hash, it lets a delivery find its one webhook row before
  anything is known about the organization. Nothing else becomes visible.
- agent_runs.trigger may now be 'webhook'.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

ORG = "app_current_org_id()"

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "webhooks",
        sa.Column("deployment_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("encrypted_secret", sa.LargeBinary(), nullable=False),
        sa.Column("secret_key_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "secret_rotated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("rate_limit_per_minute", sa.Integer(), nullable=True),
        sa.Column("accepted_total", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("rejected_total", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("refused_total", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_delivery_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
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
            "accepted_total >= 0 AND rejected_total >= 0 AND refused_total >= 0",
            name=op.f("ck_webhooks_counts_not_negative"),
        ),
        sa.CheckConstraint(
            "rate_limit_per_minute IS NULL OR rate_limit_per_minute > 0",
            name=op.f("ck_webhooks_rate_limit_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_webhooks_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["deployment_id", "org_id"],
            ["deployments.id", "deployments.org_id"],
            name=op.f("fk_webhooks_deployment_id_deployments"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_webhooks_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_webhooks")),
        sa.UniqueConstraint("id", "org_id", name="uq_webhooks_id_org_id"),
    )
    op.create_index(op.f("ix_webhooks_deployment_id"), "webhooks", ["deployment_id"], unique=False)
    op.create_index(op.f("ix_webhooks_org_id"), "webhooks", ["org_id"], unique=False)
    op.create_table(
        "webhook_events",
        sa.Column("webhook_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_webhook_events_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "org_id"],
            ["agent_runs.id", "agent_runs.org_id"],
            name=op.f("fk_webhook_events_run_id_agent_runs"),
        ),
        sa.ForeignKeyConstraint(
            ["webhook_id", "org_id"],
            ["webhooks.id", "webhooks.org_id"],
            name=op.f("fk_webhook_events_webhook_id_webhooks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_webhook_events")),
        sa.UniqueConstraint(
            "webhook_id", "event_id", name="uq_webhook_events_webhook_id_event_id"
        ),
    )
    op.create_index(op.f("ix_webhook_events_org_id"), "webhook_events", ["org_id"], unique=False)
    op.create_index(
        op.f("ix_webhook_events_webhook_id"), "webhook_events", ["webhook_id"], unique=False
    )

    # agent_runs.trigger may now be 'webhook'.
    op.drop_constraint(op.f("ck_agent_runs_trigger"), "agent_runs", type_="check")
    op.create_check_constraint(
        op.f("ck_agent_runs_trigger"),
        "agent_runs",
        "trigger IN ('manual', 'test', 'api', 'schedule', 'webhook')",
    )

    op.execute(
        """
        CREATE FUNCTION app_current_webhook_id() RETURNS uuid
        LANGUAGE sql STABLE AS
        $$ SELECT NULLIF(current_setting('app.webhook_id', true), '')::uuid $$
        """
    )
    op.execute("ALTER TABLE webhooks ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE webhooks FORCE ROW LEVEL SECURITY")
    # A delivery presents the webhook's id (it is in the address) and may see that one row, to
    # learn which organization it belongs to. The secret in it is encrypted and only the server's
    # key opens it.
    op.execute(
        f"CREATE POLICY webhooks_select ON webhooks FOR SELECT "
        f"USING (org_id = {ORG} OR id = app_current_webhook_id())"
    )
    op.execute(f"CREATE POLICY webhooks_insert ON webhooks FOR INSERT WITH CHECK (org_id = {ORG})")
    op.execute(
        f"CREATE POLICY webhooks_update ON webhooks FOR UPDATE "
        f"USING (org_id = {ORG}) WITH CHECK (org_id = {ORG})"
    )
    op.execute(f"CREATE POLICY webhooks_delete ON webhooks FOR DELETE USING (org_id = {ORG})")
    op.execute("ALTER TABLE webhook_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE webhook_events FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON webhook_events FOR ALL "
        f"USING (org_id = {ORG}) WITH CHECK (org_id = {ORG})"
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agent_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON webhooks TO agent_app;
                GRANT SELECT, INSERT, DELETE ON webhook_events TO agent_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("webhook_events")
    op.drop_table("webhooks")
    op.execute("DROP FUNCTION app_current_webhook_id()")
    # Fails, loudly, if runs started by a webhook exist: they cannot be rewritten as something
    # else, and the history is kept.
    op.drop_constraint(op.f("ck_agent_runs_trigger"), "agent_runs", type_="check")
    op.create_check_constraint(
        op.f("ck_agent_runs_trigger"),
        "agent_runs",
        "trigger IN ('manual', 'test', 'api', 'schedule')",
    )
