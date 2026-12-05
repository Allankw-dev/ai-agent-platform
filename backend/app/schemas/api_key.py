import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ApiKeyScope

Name = Annotated[str, Field(min_length=1, max_length=100)]


class ApiKeyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    scopes: Annotated[list[ApiKeyScope], Field(min_length=1)]
    # Leave out for a key that may call every deployment; otherwise only these.
    deployment_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=100)] | None = None
    expires_at: datetime | None = None
    # Requests per minute. Leave out for the platform default.
    rate_limit_per_minute: Annotated[int, Field(ge=1)] | None = None

    @field_validator("name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be blank")
        return value.strip()

    @field_validator("scopes")
    @classmethod
    def _unique(cls, value: list[ApiKeyScope]) -> list[ApiKeyScope]:
        return list(dict.fromkeys(value))

    @field_validator("deployment_ids")
    @classmethod
    def _unique_deployments(cls, value: list[uuid.UUID] | None) -> list[uuid.UUID] | None:
        return None if value is None else list(dict.fromkeys(value))

    @field_validator("expires_at")
    @classmethod
    def _future(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("expires_at needs a time zone, for example 2027-01-31T00:00:00Z")
        if value <= datetime.now(UTC):
            raise ValueError("expires_at must be in the future")
        return value


class ApiKeyRead(BaseModel):
    id: uuid.UUID
    name: str
    # The start of the key, to tell keys apart. The key itself is never shown again.
    prefix: str
    scopes: list[ApiKeyScope]
    # None: every deployment. Otherwise the only ones this key may call.
    deployment_ids: list[uuid.UUID] | None
    status: Literal["active", "revoked", "expired"]
    expires_at: datetime | None
    revoked_at: datetime | None
    last_used_at: datetime | None
    rate_limit_per_minute: int | None
    rotated_from_id: uuid.UUID | None
    created_by_id: uuid.UUID | None
    created_by_name: str | None
    created_at: datetime


class ApiKeyCreated(ApiKeyRead):
    """Returned once, when a key is created or rotated. Keep `secret`: it cannot be shown again."""

    secret: str


class AcceptedRun(BaseModel):
    """What starting a run through the API answers with."""

    model_config = ConfigDict(populate_by_name=True)

    id: uuid.UUID
    status: str
    created_at: datetime
    links: dict[str, str]


class ApiRunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[str, Field(min_length=1, max_length=20_000)]

    @field_validator("message")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message must not be blank")
        return value
