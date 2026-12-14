import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Integer, LargeBinary, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    TenantMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    enum_column,
    json_object,
    nullable_timestamp,
    tenant_fk,
)
from app.models.enums import CredentialKind, IntegrationProvider, IntegrationStatus


class Integration(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """A connected external account (e.g. a Slack workspace). Non-secret config only."""

    __tablename__ = "integrations"

    provider: Mapped[IntegrationProvider] = mapped_column(
        enum_column(IntegrationProvider, "provider")
    )
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[IntegrationStatus] = mapped_column(
        enum_column(IntegrationStatus, "status"), server_default=IntegrationStatus.ACTIVE.value
    )
    config: Mapped[dict[str, Any]] = json_object()
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_integrations_id_org_id"),
        UniqueConstraint("org_id", "provider", "name", name="uq_integrations_org_id_provider_name"),
    )


class ApprovalAlert(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """Where an organization is told that a run waits for a decision. No row means alerts are off.

    Deleting the integration deletes this with it, which turns the alerts off.
    """

    __tablename__ = "approval_alerts"

    integration_id: Mapped[uuid.UUID] = mapped_column(index=True)
    channel: Mapped[str] = mapped_column(String(21))
    # What happened to the latest alert, so an admin can see when they stop arriving. The error is
    # one of the Slack tool's own safe messages, never Slack's raw answer.
    last_attempt_at: Mapped[datetime | None] = nullable_timestamp()
    last_error: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        tenant_fk("integration_id", "integrations", ondelete="CASCADE"),
        UniqueConstraint("org_id", name="uq_approval_alerts_org_id"),
    )


class Credential(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """Encrypted secret for an integration. The API must never return this payload."""

    __tablename__ = "credentials"

    integration_id: Mapped[uuid.UUID]
    kind: Mapped[CredentialKind] = mapped_column(enum_column(CredentialKind, "kind"))
    # AES-256-GCM: nonce + ciphertext + tag, bound to this organization and integration.
    # Only app/services/credentials.py decrypts it (see docs/credentials.md).
    encrypted_payload: Mapped[bytes] = mapped_column(LargeBinary)
    key_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    expires_at: Mapped[datetime | None] = nullable_timestamp()
    # Who last saved the secret. Shown in the app; the secret itself never is.
    set_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        tenant_fk("integration_id", "integrations", ondelete="CASCADE"),
        # One secret per integration: replacing it updates this row.
        UniqueConstraint("integration_id", name="uq_credentials_integration_id"),
    )
