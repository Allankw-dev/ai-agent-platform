"""Opens an integration, secret included, for the code that must act with it.

This is one of the only two places that touch a saved secret (the other is the credentials
service it calls). It runs at the moment a tool call or a model call needs it, and hands the secret
over in an object whose repr hides it. Nothing here logs or stores it.

Callers: `DatabaseIntegrationAccess` below, for tools, and `engine/connections.py`, for an
organization's own AI key.
"""

import enum
import uuid

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.vault import VaultDecryptError, VaultNotConfiguredError
from app.db.tenancy import use_tenant
from app.models.enums import IntegrationProvider, IntegrationStatus
from app.repositories import integrations as integration_repo
from app.services import credentials as credential_service
from app.tools.base import ResolvedIntegration, ToolError

log = structlog.get_logger()


class Unavailable(enum.Enum):
    GONE = "gone"
    WRONG_TYPE = "wrong_type"
    DISABLED = "disabled"
    NO_VAULT = "no_vault"
    UNREADABLE = "unreadable"


class IntegrationUnavailableError(Exception):
    """The integration cannot be used, and why. `name` is empty when it does not exist."""

    def __init__(self, reason: Unavailable, name: str = "") -> None:
        super().__init__(reason.value)
        self.reason = reason
        self.name = name


async def open_integration(
    session: AsyncSession,
    org_id: uuid.UUID,
    integration_id: uuid.UUID,
    provider: IntegrationProvider,
) -> ResolvedIntegration:
    """The organization's integration with its secret, or IntegrationUnavailableError."""
    integration = await integration_repo.get(session, org_id, integration_id)
    if integration is None:
        raise IntegrationUnavailableError(Unavailable.GONE)
    if integration.provider is not provider:
        raise IntegrationUnavailableError(Unavailable.WRONG_TYPE, integration.name)
    if integration.status is not IntegrationStatus.ACTIVE:
        raise IntegrationUnavailableError(Unavailable.DISABLED, integration.name)
    try:
        secret = await credential_service.reveal_secret(session, org_id, integration_id)
    except VaultNotConfiguredError:
        raise IntegrationUnavailableError(Unavailable.NO_VAULT, integration.name) from None
    except VaultDecryptError:
        log.warning("integration.secret_unreadable", integration_id=str(integration_id))
        raise IntegrationUnavailableError(Unavailable.UNREADABLE, integration.name) from None
    return ResolvedIntegration(
        id=integration.id,
        provider=integration.provider,
        name=integration.name,
        config=dict(integration.config),
        secret=secret,
    )


def _tool_error(exc: IntegrationUnavailableError) -> ToolError:
    match exc.reason:
        case Unavailable.GONE:
            return ToolError(
                "The integration for this tool no longer exists. Ask an admin to choose "
                "another in the agent's settings."
            )
        case Unavailable.WRONG_TYPE:
            return ToolError("The integration for this tool is not the right type.")
        case Unavailable.DISABLED:
            return ToolError(
                f"The integration “{exc.name}” is disabled. An admin can enable it "
                "in the Integrations tab."
            )
        case Unavailable.NO_VAULT:
            return ToolError(
                "Saved credentials cannot be used because the server has no encryption key."
            )
        case Unavailable.UNREADABLE:
            return ToolError(
                f"The saved secret for “{exc.name}” could not be used. An admin "
                "should save it again."
            )


class DatabaseIntegrationAccess:
    """Loads an integration (and decrypts its secret) for one organization's tool call."""

    def __init__(self, maker: async_sessionmaker[AsyncSession], org_id: uuid.UUID) -> None:
        self._maker = maker
        self._org_id = org_id

    async def resolve(
        self, integration_id: object, provider: IntegrationProvider
    ) -> ResolvedIntegration:
        try:
            wanted = uuid.UUID(str(integration_id))
        except ValueError:
            raise ToolError(
                "This tool is not connected to an integration. Ask an admin to choose one in "
                "the agent's settings."
            ) from None

        async with self._maker() as session:
            await use_tenant(session, org_id=self._org_id)
            try:
                return await open_integration(session, self._org_id, wanted, provider)
            except IntegrationUnavailableError as exc:
                raise _tool_error(exc) from None
