import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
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
    enum_column,
    now_column,
    nullable_timestamp,
    tenant_fk,
)
from app.models.enums import CatchUpPolicy, FireOutcome


class Schedule(UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, Base):
    """Run a deployment on a cron schedule, in a time zone (Phase 6C).

    A schedule targets a deployment, not an agent, so editing the agent changes nothing about what
    it runs until a version is published.
    """

    __tablename__ = "schedules"

    deployment_id: Mapped[uuid.UUID] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(200))
    cron: Mapped[str] = mapped_column(String(100))
    timezone: Mapped[str] = mapped_column(String(64))
    # What the agent is asked each time.
    message: Mapped[str] = mapped_column(Text)
    catch_up: Mapped[CatchUpPolicy] = mapped_column(
        enum_column(CatchUpPolicy, "catch_up"), server_default=CatchUpPolicy.SKIP.value
    )
    enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    # The next moment to run, always in the future when set; null while disabled.
    next_fire_at: Mapped[datetime | None] = nullable_timestamp()
    # The moment of the most recent fire, whatever came of it.
    last_fire_at: Mapped[datetime | None] = nullable_timestamp()
    # How many moments have been missed in all, including ones too old to be listed.
    missed_total: Mapped[int] = mapped_column(Integer, server_default="0")
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    __table_args__ = (
        tenant_fk("deployment_id", "deployments"),
        UniqueConstraint("id", "org_id", name="uq_schedules_id_org_id"),
        CheckConstraint("missed_total >= 0", name="missed_total_not_negative"),
        # An enabled schedule always knows when it runs next; a disabled one never does.
        CheckConstraint(
            "(enabled AND next_fire_at IS NOT NULL) OR (NOT enabled AND next_fire_at IS NULL)",
            name="next_fire_matches_enabled",
        ),
    )


class ScheduleFire(UUIDPrimaryKeyMixin, TenantMixin, Base):
    """What happened at one moment of a schedule. Append-only.

    The unique (schedule, moment) is what guarantees one run per moment: two schedulers that race
    cannot both record it.
    """

    __tablename__ = "schedule_fires"

    schedule_id: Mapped[uuid.UUID] = mapped_column(index=True)
    # The moment the schedule meant, not the moment it was noticed.
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[FireOutcome] = mapped_column(enum_column(FireOutcome, "outcome"))
    # Why nothing started, as the same code the API would have answered with.
    reason: Mapped[str | None] = mapped_column(String(64))
    message: Mapped[str | None] = mapped_column(String(500))
    run_id: Mapped[uuid.UUID | None] = mapped_column()
    recorded_at: Mapped[datetime] = now_column()

    __table_args__ = (
        tenant_fk("schedule_id", "schedules", ondelete="CASCADE"),
        tenant_fk("run_id", "agent_runs"),
        UniqueConstraint(
            "schedule_id", "scheduled_for", name="uq_schedule_fires_schedule_id_scheduled_for"
        ),
    )


class ScheduleDue(Base):
    """Which schedules are due and when: only ids and times, kept in step with `schedules` by a
    database trigger (migration 0017).

    Every other table is hidden from the other organizations by row level security. The scheduler
    has to find due work across all of them before it knows whose it is, and this table is how: it
    has no row level security and holds nothing but identifiers and times, so seeing it reveals
    nothing about what any schedule does. The application role can read it and cannot write it.
    """

    __tablename__ = "schedule_due"

    schedule_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("schedules.id", ondelete="CASCADE"), primary_key=True
    )
    org_id: Mapped[uuid.UUID]
    next_fire_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
