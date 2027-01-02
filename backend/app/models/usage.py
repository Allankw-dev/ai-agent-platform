import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    TenantMixin,
    UUIDPrimaryKeyMixin,
    json_object,
    now_column,
    tenant_fk,
)


class UsageRecord(UUIDPrimaryKeyMixin, TenantMixin, Base):
    """One row per model call, used for billing, quotas and analytics."""

    __tablename__ = "usage_records"

    run_id: Mapped[uuid.UUID | None]
    agent_id: Mapped[uuid.UUID | None]
    model: Mapped[str] = mapped_column(String(100))
    input_tokens: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    output_tokens: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), server_default=text("0"))
    occurred_at: Mapped[datetime] = now_column()

    __table_args__ = (
        tenant_fk("run_id", "agent_runs"),
        tenant_fk("agent_id", "agents"),
        CheckConstraint("input_tokens >= 0 AND output_tokens >= 0", name="tokens_non_negative"),
        Index("ix_usage_records_org_id_occurred_at", "org_id", "occurred_at"),
    )


class OrgLimits(UUIDPrimaryKeyMixin, TenantMixin, Base):
    """An organization's own run limits. No row means the platform defaults apply."""

    __tablename__ = "org_limits"

    max_concurrent_runs: Mapped[int] = mapped_column(Integer)
    daily_token_quota: Mapped[int] = mapped_column(Integer)
    daily_cost_quota_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = now_column()

    __table_args__ = (
        UniqueConstraint("org_id", name="uq_org_limits_org_id"),
        CheckConstraint("max_concurrent_runs >= 1", name="concurrency_positive"),
        CheckConstraint("daily_token_quota >= 1000", name="token_quota_sane"),
        CheckConstraint(
            "daily_cost_quota_usd IS NULL OR daily_cost_quota_usd > 0", name="cost_quota_positive"
        ),
    )


class AuditLog(UUIDPrimaryKeyMixin, Base):
    """Append-only security log. The runtime DB role can INSERT and SELECT, never UPDATE/DELETE."""

    __tablename__ = "audit_logs"

    # Deliberately NOT a foreign key: the log must outlive the organization it describes and
    # keep pointing at it, which a FK (even ON DELETE SET NULL) would not allow.
    org_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # What that person was called at the time (never an email address), so the log still says who
    # did it after they leave. Null for entries older than the column, and for the system's own.
    actor_name: Mapped[str | None] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(100))
    resource_type: Mapped[str] = mapped_column(String(100))
    resource_id: Mapped[str | None] = mapped_column(String(100))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = json_object()
    created_at: Mapped[datetime] = now_column()

    __table_args__ = (
        Index("ix_audit_logs_org_id_created_at", "org_id", "created_at"),
        # Finds the organizations deleted long enough ago for their log to go (migration 0025).
        Index(
            "ix_audit_logs_organization_deleted",
            "created_at",
            postgresql_where=text("action = 'organization.deleted'"),
        ),
    )
