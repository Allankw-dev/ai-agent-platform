import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    TenantMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    now_column,
    nullable_timestamp,
    tenant_fk,
)


class Webhook(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """A public address that starts a run of a deployment when a signed event arrives (Phase 6D).

    The id is random and appears in the address (`/api/v1/hooks/{id}`). Knowing it is not enough:
    every delivery must be signed with the webhook's secret. The secret has to be recoverable to
    check a signature, so it is encrypted with the credential vault (never hashed), bound to this
    organization and this webhook. Only `services/credentials.py` decrypts it, and the plaintext
    never leaves that module (a test enforces this).

    Like an API key, the row can be found by its id before anything is known about its
    organization: the session carries the id in `app.webhook_id` and a row level security policy
    shows that one row (migration 0018).
    """

    __tablename__ = "webhooks"

    deployment_id: Mapped[uuid.UUID] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(200))
    # The fixed instruction the agent receives before the delivered data. The data itself is
    # wrapped as untrusted and never treated as instructions.
    instruction: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    encrypted_secret: Mapped[bytes] = mapped_column(LargeBinary)
    secret_key_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    secret_rotated_at: Mapped[datetime] = now_column()
    # Requests per minute; null means the platform default.
    rate_limit_per_minute: Mapped[int | None] = mapped_column(Integer)
    # Counts, never contents: what arrived and what came of it.
    accepted_total: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    rejected_total: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    refused_total: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    last_delivery_at: Mapped[datetime | None] = nullable_timestamp()
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        tenant_fk("deployment_id", "deployments"),
        UniqueConstraint("id", "org_id", name="uq_webhooks_id_org_id"),
        CheckConstraint(
            "rate_limit_per_minute IS NULL OR rate_limit_per_minute > 0", name="rate_limit_positive"
        ),
        CheckConstraint(
            "accepted_total >= 0 AND rejected_total >= 0 AND refused_total >= 0",
            name="counts_not_negative",
        ),
    )


class WebhookEvent(UUIDPrimaryKeyMixin, TenantMixin, Base):
    """One event a webhook turned into a run. Kept for a few days, then removed.

    The unique (webhook, event id) records that an event was delivered; the run's idempotency key
    (`webhook:<id>:<event id>`) is what guarantees one run per event, even for two deliveries that
    arrive at the same instant. Only events that started a run are recorded, so a sender whose
    delivery was refused (a quota, a paused deployment) can retry it.
    """

    __tablename__ = "webhook_events"

    webhook_id: Mapped[uuid.UUID] = mapped_column(index=True)
    event_id: Mapped[str] = mapped_column(String(128))
    run_id: Mapped[uuid.UUID] = mapped_column()
    received_at: Mapped[datetime] = now_column()

    __table_args__ = (
        tenant_fk("webhook_id", "webhooks", ondelete="CASCADE"),
        tenant_fk("run_id", "agent_runs"),
        UniqueConstraint("webhook_id", "event_id", name="uq_webhook_events_webhook_id_event_id"),
    )
