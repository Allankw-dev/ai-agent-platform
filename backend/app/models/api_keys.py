import uuid
from datetime import datetime

from sqlalchemy import ARRAY, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    TenantMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    nullable_timestamp,
    tenant_fk,
)

SCOPES = "ARRAY['runs:create', 'runs:read']::varchar[]"


class ApiKey(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """A secret that lets a program call the organization's deployments (Phase 6B).

    Only a SHA-256 hash of the key is stored, so the key itself cannot be shown again after it is
    created. The key is long and random, which is why a plain hash is enough: there is nothing to
    guess and nothing to brute-force. It is looked up by that hash (see the row level security
    policy), the same way an invitation is looked up by its token.
    """

    __tablename__ = "api_keys"

    name: Mapped[str] = mapped_column(String(100))
    # The start of the key, shown so a person can tell keys apart ("apk_ab12cd34"). Not a secret.
    prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(64))
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(32)))
    # True: any deployment of the organization. False: only those in `api_key_deployments`.
    all_deployments: Mapped[bool]
    expires_at: Mapped[datetime | None] = nullable_timestamp()
    revoked_at: Mapped[datetime | None] = nullable_timestamp()
    last_used_at: Mapped[datetime | None] = nullable_timestamp()
    # Requests per minute; null means the platform default.
    rate_limit_per_minute: Mapped[int | None] = mapped_column(Integer)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # The key this one replaced, when it was made by rotating another.
    rotated_from_id: Mapped[uuid.UUID | None] = mapped_column()

    __table_args__ = (
        tenant_fk("rotated_from_id", "api_keys"),
        UniqueConstraint("id", "org_id", name="uq_api_keys_id_org_id"),
        UniqueConstraint("key_hash", name="uq_api_keys_key_hash"),
        CheckConstraint("cardinality(scopes) > 0", name="scopes_not_empty"),
        CheckConstraint(f"scopes <@ {SCOPES}", name="scopes_known"),
        CheckConstraint(
            "rate_limit_per_minute IS NULL OR rate_limit_per_minute > 0", name="rate_limit_positive"
        ),
    )


class ApiKeyDeployment(UUIDPrimaryKeyMixin, TenantMixin, Base):
    """A deployment a restricted key may call. Fixed when the key is made; to change it, rotate."""

    __tablename__ = "api_key_deployments"

    api_key_id: Mapped[uuid.UUID] = mapped_column(index=True)
    deployment_id: Mapped[uuid.UUID] = mapped_column(index=True)

    __table_args__ = (
        tenant_fk("api_key_id", "api_keys"),
        tenant_fk("deployment_id", "deployments"),
        UniqueConstraint("api_key_id", "deployment_id", name="uq_api_key_deployments_pair"),
    )
