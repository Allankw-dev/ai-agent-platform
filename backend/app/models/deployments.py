import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    TenantMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    enum_column,
    now_column,
    tenant_fk,
)
from app.models.enums import DeploymentStatus, ReleaseAction

SLUG_PATTERN = r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$"


class Deployment(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """A published agent: a stable name that always runs one pinned version of an agent.

    Unattended triggers (API calls, schedules, webhooks) point at a deployment rather than at an
    agent, so editing an agent never changes what they run. Which version a deployment runs is its
    newest row in `deployment_releases`.
    """

    __tablename__ = "deployments"

    agent_id: Mapped[uuid.UUID] = mapped_column(index=True)
    slug: Mapped[str] = mapped_column(String(63))
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[DeploymentStatus] = mapped_column(
        enum_column(DeploymentStatus, "status"), server_default=DeploymentStatus.ACTIVE.value
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        tenant_fk("agent_id", "agents"),
        UniqueConstraint("id", "org_id", name="uq_deployments_id_org_id"),
        # Slugs are unique per organization, retired ones included (a retired slug stays reserved).
        UniqueConstraint("org_id", "slug", name="uq_deployments_org_id_slug"),
        CheckConstraint(f"slug ~ '{SLUG_PATTERN}'", name="slug_format"),
    )


class DeploymentRelease(UUIDPrimaryKeyMixin, TenantMixin, Base):
    """One publishing of a version to a deployment. Append-only: history is never rewritten.

    A rollback is a new release that points at an earlier version, so the history shows it. The
    application role has no UPDATE or DELETE on this table.
    """

    __tablename__ = "deployment_releases"

    deployment_id: Mapped[uuid.UUID] = mapped_column(index=True)
    agent_version_id: Mapped[uuid.UUID]
    # 1, 2, 3, ... per deployment, assigned under the deployment's row lock. The highest is current.
    sequence: Mapped[int] = mapped_column(Integer)
    action: Mapped[ReleaseAction] = mapped_column(enum_column(ReleaseAction, "action"))
    note: Mapped[str | None] = mapped_column(Text)
    released_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    released_at: Mapped[datetime] = now_column()

    __table_args__ = (
        tenant_fk("deployment_id", "deployments"),
        tenant_fk("agent_version_id", "agent_versions"),
        UniqueConstraint(
            "deployment_id", "sequence", name="uq_deployment_releases_deployment_id_sequence"
        ),
        CheckConstraint("sequence > 0", name="sequence_positive"),
    )
