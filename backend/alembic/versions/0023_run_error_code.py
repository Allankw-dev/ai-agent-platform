"""Why a run failed, in a form the run page can act on

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-14

Step A of docs/first-five-minutes-design.md. Nullable without a default, so the table is not
rewritten and earlier runs simply have no reason.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("agent_runs", sa.Column("error_code", sa.String(32), nullable=True))
    op.create_check_constraint(
        op.f("ck_agent_runs_error_code"), "agent_runs", "error_code IN ('model_overloaded')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_agent_runs_error_code"), "agent_runs", type_="check")
    op.drop_column("agent_runs", "error_code")
