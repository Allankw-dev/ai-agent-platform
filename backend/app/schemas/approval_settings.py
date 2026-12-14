"""Request and response shapes for an organization's approval settings."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SlackAlertSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    integration_id: uuid.UUID
    # Must be one of the integration's allowed channels.
    channel: str = Field(min_length=1, max_length=21)


class ApprovalSettingsUpdate(BaseModel):
    """Replaces the settings. `slack: null` turns the alerts off."""

    model_config = ConfigDict(extra="forbid")

    require_separate_approver: bool
    slack: SlackAlertSet | None


class SlackAlertRead(BaseModel):
    integration_id: uuid.UUID
    integration_name: str
    channel: str
    last_attempt_at: datetime | None
    last_error: str | None


class ApprovalSettingsRead(BaseModel):
    require_separate_approver: bool
    slack: SlackAlertRead | None
