"""schedules: run a deployment on a cron schedule, in a time zone

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-05

Phase 6C.
- schedules and schedule_fires (append-only): what to run and when, and what happened at each moment.
  The unique (schedule, moment) is what keeps two schedulers from running one moment twice.
- schedule_due: only ids and times of the schedules that are due, kept in step with `schedules` by a
  trigger. It has no row level security, deliberately: the scheduler must find due work in every
  organization before it knows whose it is, and this holds nothing but identifiers and times. The
  application role can read it and cannot write it; only the trigger does, as the table's owner.
- agent_runs.trigger may now be 'schedule'.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

ORG = "app_current_org_id()"

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "schedules",
        sa.Column("deployment_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("cron", sa.String(length=100), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "catch_up",
            sa.Enum(
                "skip",
                "run_once",
                name="catch_up",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="skip",
            nullable=False,
        ),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("next_fire_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_fire_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("missed_total", sa.Integer(), server_default="0", nullable=False),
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
            "(enabled AND next_fire_at IS NOT NULL) OR (NOT enabled AND next_fire_at IS NULL)",
            name=op.f("ck_schedules_next_fire_matches_enabled"),
        ),
        sa.CheckConstraint(
            "missed_total >= 0", name=op.f("ck_schedules_missed_total_not_negative")
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_schedules_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["deployment_id", "org_id"],
            ["deployments.id", "deployments.org_id"],
            name=op.f("fk_schedules_deployment_id_deployments"),
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_schedules_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_schedules")),
        sa.UniqueConstraint("id", "org_id", name="uq_schedules_id_org_id"),
    )
    op.create_index(
        op.f("ix_schedules_deployment_id"), "schedules", ["deployment_id"], unique=False
    )
    op.create_index(op.f("ix_schedules_org_id"), "schedules", ["org_id"], unique=False)
    op.create_table(
        "schedule_due",
        sa.Column("schedule_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("next_fire_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["schedule_id"],
            ["schedules.id"],
            name=op.f("fk_schedule_due_schedule_id_schedules"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("schedule_id", name=op.f("pk_schedule_due")),
    )
    op.create_index(
        op.f("ix_schedule_due_next_fire_at"), "schedule_due", ["next_fire_at"], unique=False
    )
    op.create_table(
        "schedule_fires",
        sa.Column("schedule_id", sa.Uuid(), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "outcome",
            sa.Enum(
                "started",
                "missed",
                "skipped",
                "failed",
                name="outcome",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=64), nullable=True),
        sa.Column("message", sa.String(length=500), nullable=True),
        sa.Column("run_id", sa.Uuid(), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_schedule_fires_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "org_id"],
            ["agent_runs.id", "agent_runs.org_id"],
            name=op.f("fk_schedule_fires_run_id_agent_runs"),
        ),
        sa.ForeignKeyConstraint(
            ["schedule_id", "org_id"],
            ["schedules.id", "schedules.org_id"],
            name=op.f("fk_schedule_fires_schedule_id_schedules"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_schedule_fires")),
        sa.UniqueConstraint(
            "schedule_id", "scheduled_for", name="uq_schedule_fires_schedule_id_scheduled_for"
        ),
    )
    op.create_index(op.f("ix_schedule_fires_org_id"), "schedule_fires", ["org_id"], unique=False)
    op.create_index(
        op.f("ix_schedule_fires_schedule_id"), "schedule_fires", ["schedule_id"], unique=False
    )

    # agent_runs.trigger may now be 'schedule'.
    op.drop_constraint(op.f("ck_agent_runs_trigger"), "agent_runs", type_="check")
    op.create_check_constraint(
        op.f("ck_agent_runs_trigger"),
        "agent_runs",
        "trigger IN ('manual', 'test', 'api', 'schedule')",
    )

    for table in ("schedules", "schedule_fires"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} FOR ALL "
            f"USING (org_id = {ORG}) WITH CHECK (org_id = {ORG})"
        )

    # Keep schedule_due in step with schedules. Runs as the table's owner so the application role
    # needs no write access to it.
    op.execute(
        """
        CREATE FUNCTION schedule_due_sync() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
        BEGIN
            IF NEW.enabled AND NEW.next_fire_at IS NOT NULL THEN
                INSERT INTO schedule_due (schedule_id, org_id, next_fire_at)
                VALUES (NEW.id, NEW.org_id, NEW.next_fire_at)
                ON CONFLICT (schedule_id) DO UPDATE
                    SET org_id = EXCLUDED.org_id, next_fire_at = EXCLUDED.next_fire_at;
            ELSE
                DELETE FROM schedule_due WHERE schedule_id = NEW.id;
            END IF;
            RETURN NEW;
        END
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION schedule_due_sync() FROM PUBLIC")
    op.execute(
        "CREATE TRIGGER schedules_due_sync AFTER INSERT OR UPDATE ON schedules "
        "FOR EACH ROW EXECUTE FUNCTION schedule_due_sync()"
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agent_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON schedules TO agent_app;
                GRANT SELECT, INSERT ON schedule_fires TO agent_app;
                GRANT SELECT ON schedule_due TO agent_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER schedules_due_sync ON schedules")
    op.execute("DROP FUNCTION schedule_due_sync()")
    op.drop_table("schedule_fires")
    op.drop_table("schedule_due")
    op.drop_table("schedules")
    # Fails, loudly, if runs started by a schedule exist: they cannot be rewritten as something
    # else, and the history is kept.
    op.drop_constraint(op.f("ck_agent_runs_trigger"), "agent_runs", type_="check")
    op.create_check_constraint(
        op.f("ck_agent_runs_trigger"), "agent_runs", "trigger IN ('manual', 'test', 'api')"
    )
