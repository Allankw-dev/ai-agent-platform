"""The audit log remembers what the person was called

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-14

Step C of docs/first-five-minutes-design.md. Row Level Security hides people who are no longer
members, so an approval lost "who allowed it" the day that person left. Nullable without a default:
the table is not rewritten, and older entries fall back to looking the person up.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("audit_logs", sa.Column("actor_name", sa.String(200), nullable=True))


def downgrade() -> None:
    op.drop_column("audit_logs", "actor_name")
