"""deployments: publish an agent version under a stable name

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-03

Phase 6A.
- deployments: a stable name (slug, unique per organization) that runs one pinned version of an
  agent. Unattended triggers (API, schedules, webhooks) will point at these.
- deployment_releases: every publishing of a version to a deployment, append-only. The newest
  (highest sequence) is the one the deployment runs; a rollback is a new release of an older
  version. The application role is given no UPDATE or DELETE on it, so history cannot be rewritten.
- agent_runs.deployment_id: which deployment a run was started through (null for agent runs).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

ORG = "app_current_org_id()"


revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "deployments",
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=63), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "active",
                "paused",
                "retired",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="active",
            nullable=False,
        ),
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
            "slug ~ '^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$'", name=op.f("ck_deployments_slug_format")
        ),
        sa.ForeignKeyConstraint(
            ["agent_id", "org_id"],
            ["agents.id", "agents.org_id"],
            name=op.f("fk_deployments_agent_id_agents"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_deployments_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_deployments_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deployments")),
        sa.UniqueConstraint("id", "org_id", name="uq_deployments_id_org_id"),
        sa.UniqueConstraint("org_id", "slug", name="uq_deployments_org_id_slug"),
    )
    op.create_index(op.f("ix_deployments_agent_id"), "deployments", ["agent_id"], unique=False)
    op.create_index(op.f("ix_deployments_org_id"), "deployments", ["org_id"], unique=False)
    op.create_table(
        "deployment_releases",
        sa.Column("deployment_id", sa.Uuid(), nullable=False),
        sa.Column("agent_version_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column(
            "action",
            sa.Enum(
                "publish",
                "rollback",
                name="action",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("released_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "released_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("sequence > 0", name=op.f("ck_deployment_releases_sequence_positive")),
        sa.ForeignKeyConstraint(
            ["agent_version_id", "org_id"],
            ["agent_versions.id", "agent_versions.org_id"],
            name=op.f("fk_deployment_releases_agent_version_id_agent_versions"),
        ),
        sa.ForeignKeyConstraint(
            ["deployment_id", "org_id"],
            ["deployments.id", "deployments.org_id"],
            name=op.f("fk_deployment_releases_deployment_id_deployments"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_deployment_releases_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["released_by_id"],
            ["users.id"],
            name=op.f("fk_deployment_releases_released_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deployment_releases")),
        sa.UniqueConstraint(
            "deployment_id", "sequence", name="uq_deployment_releases_deployment_id_sequence"
        ),
    )
    op.create_index(
        op.f("ix_deployment_releases_deployment_id"),
        "deployment_releases",
        ["deployment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_deployment_releases_org_id"), "deployment_releases", ["org_id"], unique=False
    )
    op.add_column("agent_runs", sa.Column("deployment_id", sa.Uuid(), nullable=True))
    op.create_index(
        op.f("ix_agent_runs_deployment_id"), "agent_runs", ["deployment_id"], unique=False
    )
    op.create_foreign_key(
        op.f("fk_agent_runs_deployment_id_deployments"),
        "agent_runs",
        "deployments",
        ["deployment_id", "org_id"],
        ["id", "org_id"],
    )

    for table in ("deployments", "deployment_releases"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} FOR ALL "
            f"USING (org_id = {ORG}) WITH CHECK (org_id = {ORG})"
        )
    # Deployments are retired, never deleted. Releases are history: read and add only.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agent_app') THEN
                GRANT SELECT, INSERT, UPDATE ON deployments TO agent_app;
                GRANT SELECT, INSERT ON deployment_releases TO agent_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_agent_runs_deployment_id_deployments"), "agent_runs", type_="foreignkey"
    )
    op.drop_index(op.f("ix_agent_runs_deployment_id"), table_name="agent_runs")
    op.drop_column("agent_runs", "deployment_id")
    op.drop_index(op.f("ix_deployment_releases_org_id"), table_name="deployment_releases")
    op.drop_index(op.f("ix_deployment_releases_deployment_id"), table_name="deployment_releases")
    op.drop_table("deployment_releases")
    op.drop_index(op.f("ix_deployments_org_id"), table_name="deployments")
    op.drop_index(op.f("ix_deployments_agent_id"), table_name="deployments")
    op.drop_table("deployments")
