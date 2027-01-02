import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str | None
    avatar_url: str | None
    is_super_admin: bool
    created_at: datetime


class AccountDeletion(BaseModel):
    """The person types their email address to show they mean it."""

    model_config = ConfigDict(extra="forbid")

    confirm_email: str = Field(min_length=1, max_length=320, examples=["ada@example.com"])
