import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import CatchUpPolicy, FireOutcome

Name = Annotated[str, Field(min_length=1, max_length=200)]
Cron = Annotated[str, Field(min_length=1, max_length=100)]
Zone = Annotated[str, Field(min_length=1, max_length=64)]
Message = Annotated[str, Field(min_length=1, max_length=20_000)]


def _not_blank(value: str, what: str) -> str:
    if not value.strip():
        raise ValueError(f"{what} must not be blank")
    return value


class ScheduleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deployment_id: uuid.UUID
    name: Name
    # Five fields: minute hour day-of-month month day-of-week, for example "0 9 * * MON-FRI".
    cron: Cron
    # An IANA time zone name, for example "Africa/Nairobi".
    timezone: Zone
    # What the agent is asked every time the schedule runs.
    message: Message
    catch_up: CatchUpPolicy = CatchUpPolicy.SKIP
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return _not_blank(value, "name").strip()

    @field_validator("message")
    @classmethod
    def _message(cls, value: str) -> str:
        return _not_blank(value, "message")


class ScheduleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    cron: Cron | None = None
    timezone: Zone | None = None
    message: Message | None = None
    catch_up: CatchUpPolicy | None = None

    @model_validator(mode="after")
    def _something(self) -> "ScheduleUpdate":
        if not self.model_fields_set:
            raise ValueError("send at least one field to change")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("fields that are sent cannot be null")
        return self

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else _not_blank(value, "name").strip()

    @field_validator("message")
    @classmethod
    def _message(cls, value: str | None) -> str | None:
        return None if value is None else _not_blank(value, "message")


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cron: Cron
    timezone: Zone
    count: Annotated[int, Field(ge=1, le=10)] = 5


class Moment(BaseModel):
    utc: datetime
    # The same moment on the clock of the schedule's own time zone, with its offset.
    local: str


class SchedulePreview(BaseModel):
    cron: str
    timezone: str
    moments: list[Moment]


class FireSummary(BaseModel):
    scheduled_for: datetime
    outcome: FireOutcome
    reason: str | None


class ScheduleRead(BaseModel):
    id: uuid.UUID
    deployment_id: uuid.UUID
    deployment_name: str
    deployment_slug: str
    name: str
    cron: str
    timezone: str
    message: str
    catch_up: CatchUpPolicy
    enabled: bool
    next_fire_at: datetime | None
    next_fire_local: str | None
    last_fire_at: datetime | None
    missed_total: int
    last_fire: FireSummary | None
    created_at: datetime


class FireRead(BaseModel):
    id: uuid.UUID
    scheduled_for: datetime
    outcome: FireOutcome
    reason: str | None
    message: str | None
    run_id: uuid.UUID | None
    recorded_at: datetime
