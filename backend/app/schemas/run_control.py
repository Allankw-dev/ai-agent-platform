import uuid
from datetime import datetime

from pydantic import BaseModel


class RunControlRead(BaseModel):
    """Whether this organization's runs are stopped, and by whom."""

    stopped: bool
    stopped_at: datetime | None
    stopped_by_id: uuid.UUID | None
    stopped_by_name: str | None


class RunStopRead(RunControlRead):
    """The result of stopping: the state afterwards, and how many open runs it cancelled."""

    cancelled_runs: int
