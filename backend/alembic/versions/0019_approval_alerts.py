"""approval alerts in Slack, and requiring a different person to approve

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-14

Phase 6D.
- approval_alerts: at most one row per organization, saying which Slack integration and channel are
  told when a run waits for a decision. No row means alerts are off. It goes with its integration.
- organizations.require_separate_approver: the person who started a run may not approve its actions.
  It is on organizations, not on approval_alerts, so that deleting a Slack integration can never
  switch this rule off as a side effect.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

ORG = "app_current_org_id()"

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column(
            "require_separate_approver",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.create_table(
        "approval_alerts",
        sa.Column("integration_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(length=21), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=500), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["integration_id", "org_id"],
            ["integrations.id", "integrations.org_id"],
            name=op.f("fk_approval_alerts_integration_id_integrations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_approval_alerts_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approval_alerts")),
        sa.UniqueConstraint("org_id", name="uq_approval_alerts_org_id"),
    )
    op.create_index(op.f("ix_approval_alerts_org_id"), "approval_alerts", ["org_id"])
    op.create_index(
        op.f("ix_approval_alerts_integration_id"), "approval_alerts", ["integration_id"]
    )

    op.execute("ALTER TABLE approval_alerts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE approval_alerts FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON approval_alerts FOR ALL "
        f"USING (org_id = {ORG}) WITH CHECK (org_id = {ORG})"
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agent_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON approval_alerts TO agent_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_table("approval_alerts")
    op.drop_column("organizations", "require_separate_approver")
