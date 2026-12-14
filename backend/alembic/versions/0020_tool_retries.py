"""opt-in retries for tools that need no approval

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-14

Phase 6D.
- agent_tools.max_attempts: how often one call of the tool may be attempted (1 to 3). Existing
  agents keep 1, so nothing changes for them.
- The check `retry_only_without_approval` makes the safety rule hold in the database as well: a
  tool that needs a person's approval can never be set to repeat itself.
- run_steps.attempts: how often the step's tool was tried.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "agent_tools",
        sa.Column("max_attempts", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_agent_tools_max_attempts_range"), "agent_tools", "max_attempts BETWEEN 1 AND 3"
    )
    op.create_check_constraint(
        op.f("ck_agent_tools_retry_only_without_approval"),
        "agent_tools",
        "max_attempts = 1 OR NOT requires_approval",
    )
    op.add_column(
        "run_steps",
        sa.Column("attempts", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("run_steps", "attempts")
    op.drop_constraint(
        op.f("ck_agent_tools_retry_only_without_approval"), "agent_tools", type_="check"
    )
    op.drop_constraint(op.f("ck_agent_tools_max_attempts_range"), "agent_tools", type_="check")
    op.drop_column("agent_tools", "max_attempts")
