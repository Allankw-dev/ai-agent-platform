"""More AI providers: OpenRouter, Groq, Mistral, DeepSeek, and any service by address

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-14

Step B of docs/ai-connections-design.md. Only the lists of allowed kinds grow.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SERVICES = ("openrouter", "groq", "mistral", "deepseek")
OLD_KINDS = ("github", "gmail", "slack", "google_calendar", "http", "webhook", "gemini")
NEW_KINDS = (*OLD_KINDS, *SERVICES, "custom_ai")
OLD_PROVIDERS = ("gemini", "anthropic")
NEW_PROVIDERS = (*OLD_PROVIDERS, *SERVICES, "custom")


def _listed(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _allow(table: str, values: tuple[str, ...]) -> None:
    name = op.f(f"ck_{table}_provider")
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, f"provider IN ({_listed(values)})")


def upgrade() -> None:
    for table in ("integrations", "tools"):
        _allow(table, NEW_KINDS)
    _allow("agent_versions", NEW_PROVIDERS)


def downgrade() -> None:
    # The older schema has no such kinds, so these connections (and their keys) cannot stay.
    op.execute(f"DELETE FROM integrations WHERE provider NOT IN ({_listed(OLD_KINDS)})")
    # The versions stay, with their runs. They say "uses a connection" and have none, so they ask
    # for another one to be chosen instead of running somewhere else.
    op.execute(
        "UPDATE agent_versions SET provider = 'gemini', uses_connection = true, "
        f"connection_id = NULL WHERE provider NOT IN ({_listed(OLD_PROVIDERS)})"
    )
    _allow("agent_versions", OLD_PROVIDERS)
    for table in ("integrations", "tools"):
        _allow(table, OLD_KINDS)
