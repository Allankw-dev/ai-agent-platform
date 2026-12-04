"""Importing this package registers every model on Base.metadata (needed by Alembic)."""

from app.models import (
    agents,
    conversations,
    deployments,
    identity,
    integrations,
    invitations,
    runs,
    usage,
)
from app.models.base import Base

__all__ = [
    "Base",
    "agents",
    "conversations",
    "deployments",
    "identity",
    "integrations",
    "invitations",
    "runs",
    "usage",
]
