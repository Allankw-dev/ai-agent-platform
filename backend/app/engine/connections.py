"""The model client for an organization's own AI connection.

A connection is an integration of an AI kind, whose secret is the organization's key. There is no
fallback here, on purpose: a connection that is disabled, deleted, or has no usable key is an error
that says so, never a reason to use another key. This module handles keys, so it writes no logs.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.tenancy import use_tenant
from app.engine.llm import (
    LLMClient,
    LLMError,
    ProviderClient,
    get_llm_client,
    limited,
    provider_client,
)
from app.models.enums import AI_CONNECTIONS, LLMProvider
from app.tools.integration_access import (
    IntegrationUnavailableError,
    Unavailable,
    open_integration,
)

DELETED = "The AI connection this agent used was deleted. Choose another in the agent's settings."


def disabled(name: str) -> str:
    return (
        f"The AI connection “{name}” is disabled. An admin can enable it on the Connections page."
    )


def no_key(name: str) -> str:
    return (
        f"The AI connection “{name}” has no key saved. An admin can add it on the Connections page."
    )


def _explain(exc: IntegrationUnavailableError) -> str:
    match exc.reason:
        case Unavailable.GONE:
            return DELETED
        case Unavailable.WRONG_TYPE:
            return f"The AI connection “{exc.name}” is for another provider."
        case Unavailable.DISABLED:
            return disabled(exc.name)
        case Unavailable.NO_VAULT:
            return "Saved keys cannot be used because the server has no encryption key."
        case Unavailable.UNREADABLE:
            return (
                f"The key saved for “{exc.name}” could not be used. An admin should save it again."
            )


async def connection_client(
    session: AsyncSession,
    org_id: uuid.UUID,
    connection_id: uuid.UUID,
    provider: LLMProvider,
    *,
    timeout_seconds: float | None = None,
) -> ProviderClient:
    """The provider's client using this connection's key, or LLMError with a message to show."""
    kind = AI_CONNECTIONS.get(provider)
    if kind is None:
        raise LLMError(f"The {provider.value} provider is not implemented yet.")
    try:
        connection = await open_integration(session, org_id, connection_id, kind)
    except IntegrationUnavailableError as exc:
        raise LLMError(_explain(exc)) from None
    if not connection.secret:
        raise LLMError(no_key(connection.name))
    return provider_client(
        provider,
        connection.secret,
        key_name=f"the key saved for “{connection.name}”",
        base_url=connection.config.get("base_url"),
        timeout_seconds=timeout_seconds,
    )


async def client_for_run(
    maker: async_sessionmaker[AsyncSession],
    org_id: uuid.UUID,
    provider: LLMProvider,
    *,
    uses_connection: bool,
    connection_id: uuid.UUID | None,
) -> LLMClient:
    """What a run of an agent version calls its model with."""
    if not uses_connection:
        return get_llm_client(provider)
    if connection_id is None:
        raise LLMError(DELETED)
    async with maker() as session:
        await use_tenant(session, org_id=org_id)
        client = await connection_client(session, org_id, connection_id, provider)
    return limited(client, provider, scope=str(connection_id))
