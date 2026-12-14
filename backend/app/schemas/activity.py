import enum
import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import OrgRole, RunTrigger


class ActivityAbout(enum.StrEnum):
    """The three parts of the Activity page. Every entry belongs to exactly one."""

    APPROVALS = "approvals"
    RUNS = "runs"
    SETTINGS = "settings"  # people, agents and everything else somebody set up or changed


class ActivityThing(BaseModel):
    id: uuid.UUID
    name: str | None
    # Whether there is still something to open.
    exists: bool


class ActivityItem(BaseModel):
    """One line of the Activity page: chosen fields only.

    Never add the entry's `details` or its IP address here, nor anybody's email address.
    """

    id: uuid.UUID
    at: datetime
    action: str
    # Who did it. Null when no person did, or when the log no longer knows who it was.
    person: str | None = None
    agent: ActivityThing | None = None
    # What else it is about: a connection, a deployment, a schedule, a webhook or a person.
    subject: ActivityThing | None = None
    tool_key: str | None = None
    tool_name: str | None = None
    run_id: uuid.UUID | None = None
    approval_id: uuid.UUID | None = None
    # What started a run.
    trigger: RunTrigger | None = None
    version: int | None = None
    role: OrgRole | None = None
    # An approval that still needs a decision.
    waiting: bool = False
    has_note: bool = False


class ActivityPage(BaseModel):
    items: list[ActivityItem]
    # Send it back as `before` to read on. Null at the end.
    next: str | None
