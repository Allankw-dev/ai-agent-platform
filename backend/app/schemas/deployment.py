import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.deployments import SLUG_PATTERN
from app.models.enums import DeploymentStatus, ReleaseAction

Name = Annotated[str, Field(min_length=1, max_length=200)]
Slug = Annotated[str, Field(min_length=1, max_length=63, pattern=SLUG_PATTERN)]
Note = Annotated[str, Field(max_length=500)]


class DeploymentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: uuid.UUID
    name: Name
    # Lowercase letters, digits and hyphens. Derived from the name when left out.
    slug: Slug | None = None
    # Which version to publish first. The agent's current version when left out.
    version_id: uuid.UUID | None = None
    note: Note | None = None

    @field_validator("name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be blank")
        return value.strip()


class DeploymentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name

    @field_validator("name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be blank")
        return value.strip()


class PublishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: uuid.UUID
    note: Note | None = None


class RollbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Which earlier release to go back to. The one before the current release when left out.
    release_id: uuid.UUID | None = None
    note: Note | None = None


class DeploymentRead(BaseModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    agent_name: str
    slug: str
    name: str
    status: DeploymentStatus
    # What the deployment runs now (its newest release).
    version_id: uuid.UUID
    version: int
    released_at: datetime
    created_at: datetime
    updated_at: datetime


class ReleaseRead(BaseModel):
    id: uuid.UUID
    sequence: int
    action: ReleaseAction
    agent_version_id: uuid.UUID
    agent_version: int
    note: str | None
    released_by_id: uuid.UUID | None
    released_by_name: str | None
    released_at: datetime
    is_current: bool
