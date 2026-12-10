import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import RunStatus

Name = Annotated[str, Field(min_length=1, max_length=200)]
# Kept short so the instruction and the delivered data together fit in one run's message.
Instruction = Annotated[str, Field(min_length=1, max_length=2_000)]
RateLimit = Annotated[int, Field(ge=1)]

# Fields a caller may send as null in an update: the rate limit, to go back to the default.
NULLABLE = frozenset({"rate_limit_per_minute"})


def _not_blank(value: str, what: str) -> str:
    if not value.strip():
        raise ValueError(f"{what} must not be blank")
    return value


class WebhookCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    deployment_id: uuid.UUID
    name: Name
    # What the agent is asked to do with each delivery. The delivered data follows it, wrapped as
    # untrusted data.
    instruction: Instruction
    enabled: bool = True
    # Deliveries per minute; omitted means the platform default.
    rate_limit_per_minute: RateLimit | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return _not_blank(value, "name").strip()

    @field_validator("instruction")
    @classmethod
    def _instruction(cls, value: str) -> str:
        return _not_blank(value, "instruction")


class WebhookUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    instruction: Instruction | None = None
    rate_limit_per_minute: RateLimit | None = None

    @model_validator(mode="after")
    def _something(self) -> "WebhookUpdate":
        if not self.model_fields_set:
            raise ValueError("send at least one field to change")
        if any(
            getattr(self, field) is None for field in self.model_fields_set if field not in NULLABLE
        ):
            raise ValueError("only rate_limit_per_minute may be null")
        return self

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else _not_blank(value, "name").strip()

    @field_validator("instruction")
    @classmethod
    def _instruction(cls, value: str | None) -> str | None:
        return None if value is None else _not_blank(value, "instruction")


class WebhookRead(BaseModel):
    id: uuid.UUID
    deployment_id: uuid.UUID
    deployment_name: str
    deployment_slug: str
    name: str
    instruction: str
    enabled: bool
    # Where to send deliveries, relative to the API's address.
    path: str
    secret_rotated_at: datetime
    rate_limit_per_minute: int | None
    effective_rate_limit_per_minute: int
    accepted_total: int
    rejected_total: int
    refused_total: int
    last_delivery_at: datetime | None
    created_at: datetime


class WebhookWithSecret(WebhookRead):
    """Answer to creating a webhook or rotating its secret: the only time the secret is shown."""

    secret: str


class DeliveryRead(BaseModel):
    id: uuid.UUID
    event_id: str
    run_id: uuid.UUID
    run_status: RunStatus | None
    received_at: datetime


class DeliveryAccepted(BaseModel):
    """What a sender is told about a delivery that was accepted."""

    run_id: uuid.UUID
    # True when this event id was delivered before: nothing new was started.
    duplicate: bool
