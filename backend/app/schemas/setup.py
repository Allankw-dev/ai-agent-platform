import uuid

from pydantic import BaseModel


class SetupStatus(BaseModel):
    """How far an organization has come with its first agent."""

    # Agents can reach a model: through a usable AI connection, or the server's shared key.
    ai_ready: bool
    # The newest agent that can be run, to try next.
    agent_id: uuid.UUID | None
    # An agent has finished a run successfully at least once.
    answered: bool
