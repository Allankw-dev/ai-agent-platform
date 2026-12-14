"""An organization's own AI keys: choosing, testing, and checking them before a run starts.

A connection is an integration of an AI kind, so creating, changing and deleting one is the
integrations service's work. The worker's side (using the key) is in `app/engine/connections.py`.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.context import OrgContext
from app.core.errors import ApiError
from app.engine import connections, model_catalog
from app.engine.llm import CONNECT_FIRST, LLMError, platform_key
from app.models.agents import AgentVersion
from app.models.enums import AI_CONNECTIONS, IntegrationStatus, LLMProvider
from app.repositories import integrations as integration_repo
from app.schemas.agent import NAME_PATTERN
from app.schemas.ai_connection import AiStatus, ConnectionModels, ModelRead

# Someone is waiting for the answer on a page, and listing models is quick.
TEST_TIMEOUT_SECONDS = 15.0


async def status(session: AsyncSession, ctx: OrgContext) -> AiStatus:
    return AiStatus(
        platform_key=platform_key(LLMProvider.GEMINI) is not None,
        connected=await integration_repo.has_usable(session, ctx.org_id, AI_CONNECTIONS.values()),
    )


async def check_choice(
    session: AsyncSession, org_id: uuid.UUID, provider: LLMProvider, connection_id: uuid.UUID
) -> None:
    """Whether an agent of this organization may be saved with this connection."""
    connection = await integration_repo.get(session, org_id, connection_id)
    if connection is None:
        raise connection_not_found()
    if connection.provider is not AI_CONNECTIONS.get(provider):
        raise ApiError(
            422,
            "ai_connection_wrong_type",
            f"“{connection.name}” is not a connection to {provider.value}.",
        )
    if connection.status is not IntegrationStatus.ACTIVE:
        raise ApiError(422, "ai_connection_disabled", connections.disabled(connection.name))


def connection_not_found() -> ApiError:
    return ApiError(
        422,
        "ai_connection_not_found",
        "The AI connection chosen for this agent does not exist. Choose another.",
    )


async def require_ready(session: AsyncSession, org_id: uuid.UUID, version: AgentVersion) -> None:
    """Refuse a run that could only fail in the worker, with the reason, before it is queued.

    The worker checks again: a connection can be disabled or deleted while a run waits.
    """
    if not version.uses_connection:
        if platform_key(version.provider) is None:
            raise ApiError(503, "ai_not_configured", CONNECT_FIRST)
        return
    row = (
        await integration_repo.get_row(session, org_id, version.connection_id)
        if version.connection_id
        else None
    )
    if row is None:
        problem = connections.DELETED
    elif row.integration.status is not IntegrationStatus.ACTIVE:
        problem = connections.disabled(row.integration.name)
    elif not row.has_credential:
        problem = connections.no_key(row.integration.name)
    else:
        return
    raise ApiError(409, "ai_connection_unusable", problem)


async def list_models(
    session: AsyncSession, ctx: OrgContext, integration_id: uuid.UUID
) -> ConnectionModels:
    """Ask the provider which models the connection's key can use. Generates no text."""
    integration = await integration_repo.get(session, ctx.org_id, integration_id)
    if integration is None:
        raise ApiError(404, "integration_not_found", "Integration not found.")
    provider = next(
        (llm for llm, kind in AI_CONNECTIONS.items() if kind is integration.provider), None
    )
    if provider is None:
        raise ApiError(
            422, "not_an_ai_connection", f"“{integration.name}” is not an AI connection."
        )
    try:
        client = await connections.connection_client(
            session, ctx.org_id, integration_id, provider, timeout_seconds=TEST_TIMEOUT_SECONDS
        )
        await session.rollback()  # hold no database connection while waiting for the provider
        models = await client.list_models()
    except LLMError as exc:
        raise ApiError(422, "ai_connection_failed", str(exc)) from exc
    usable = [model for model in models if NAME_PATTERN.match(model.id)]  # can be saved in an agent
    offered = model_catalog.choices(provider, usable)
    return ConnectionModels(models=[ModelRead.model_validate(model) for model in offered])
