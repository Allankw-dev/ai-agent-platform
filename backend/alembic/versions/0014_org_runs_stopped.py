"""emergency stop: an organization can stop all of its runs

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-02

Phase 5E.
- organizations.runs_stopped_at / runs_stopped_by_id: set while an owner or admin has stopped all of
  the organization's runs. Creating a run is refused while it is set, and the stop itself cancels
  every open run in the same transaction (see services/run_controls.py).

The design put these two fields on org_limits. They live on organizations instead: org_limits has no
row until an admin customizes the limits, and "reset limits to the platform defaults" deletes that
row, which would have switched the emergency stop off as a side effect.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("runs_stopped_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("organizations", sa.Column("runs_stopped_by_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_organizations_runs_stopped_by_id_users"),
        "organizations",
        "users",
        ["runs_stopped_by_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_organizations_runs_stopped_by_id_users"), "organizations", type_="foreignkey"
    )
    op.drop_column("organizations", "runs_stopped_by_id")
    op.drop_column("organizations", "runs_stopped_at")
