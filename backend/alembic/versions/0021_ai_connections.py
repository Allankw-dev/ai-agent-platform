"""AI connections: an organization's own key for an AI provider

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-14

Step A of docs/ai-connections-design.md.
- Integrations can be of the kind `gemini`.
- agent_versions.connection_id: the connection whose key runs the version. The foreign key includes
  org_id, so it can only be one of the same organization.
- agent_versions.uses_connection stays true when the connection is deleted (only the id is
  cleared), so such a version stops working instead of moving to the platform's key.
Existing versions keep using the platform's key.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KINDS = ("github", "gmail", "slack", "google_calendar", "http", "webhook")
NEW_KINDS = (*OLD_KINDS, "gemini")


def _allow_kinds(table: str, kinds: tuple[str, ...]) -> None:
    name = op.f(f"ck_{table}_provider")
    op.drop_constraint(name, table, type_="check")
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint(name, table, f"provider IN ({listed})")


def upgrade() -> None:
    for table in ("integrations", "tools"):
        _allow_kinds(table, NEW_KINDS)
    op.add_column(
        "agent_versions",
        sa.Column("uses_connection", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("agent_versions", sa.Column("connection_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_agent_versions_connection_id"), "agent_versions", ["connection_id"])
    op.create_foreign_key(
        op.f("fk_agent_versions_connection_id_integrations"),
        "agent_versions",
        "integrations",
        ["connection_id", "org_id"],
        ["id", "org_id"],
        ondelete="SET NULL (connection_id)",
    )
    op.create_check_constraint(
        op.f("ck_agent_versions_connection_is_used"),
        "agent_versions",
        "uses_connection OR connection_id IS NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_agent_versions_connection_is_used"), "agent_versions", type_="check"
    )
    op.drop_constraint(
        op.f("fk_agent_versions_connection_id_integrations"), "agent_versions", type_="foreignkey"
    )
    op.drop_index(op.f("ix_agent_versions_connection_id"), table_name="agent_versions")
    op.drop_column("agent_versions", "connection_id")
    op.drop_column("agent_versions", "uses_connection")
    # The older schema has no such kind, so these connections (and their keys) cannot stay.
    op.execute("DELETE FROM integrations WHERE provider = 'gemini'")
    for table in ("integrations", "tools"):
        _allow_kinds(table, OLD_KINDS)
