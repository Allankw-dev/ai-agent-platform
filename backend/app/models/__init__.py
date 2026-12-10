"""Importing this package registers every model on Base.metadata (needed by Alembic)."""

from app.models import (
    agents,
    api_keys,
    conversations,
    deployments,
    identity,
    integrations,
    invitations,
    runs,
    schedules,
    usage,
    webhooks,
)
from app.models.base import Base

__all__ = [
    "Base",
    "agents",
    "api_keys",
    "conversations",
    "deployments",
    "identity",
    "integrations",
    "invitations",
    "runs",
    "schedules",
    "usage",
    "webhooks",
]
