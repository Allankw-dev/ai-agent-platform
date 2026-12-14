from pydantic import BaseModel, ConfigDict


class ModelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    recommended: bool
    preview: bool  # may change or be busy without notice


class ConnectionModels(BaseModel):
    """What an AI connection's key can use. Getting this answer proves that the key works."""

    models: list[ModelRead]


class AiStatus(BaseModel):
    """Whether this organization's agents can reach a model at all."""

    # The server has a key of its own and shares it with organizations.
    platform_key: bool
    # At least one AI connection is enabled and has a key saved.
    connected: bool
