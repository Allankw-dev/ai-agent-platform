"""Telling an organization, in Slack, that a run waits for a person's decision.

An alert names the agent and the tool and links to the request. It never carries the action's
arguments, the model's reasoning or the run's message: those may be sensitive, and Slack is a third
party. The person reads them after following the link and signing in.

Sending is best effort and happens after the run is safely parked. Whatever goes wrong here is
recorded on the settings, where an admin can see it, and never reaches the run.
"""

import uuid

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.db.tenancy import use_tenant
from app.models.enums import IntegrationProvider
from app.repositories import approval_settings as settings_repo
from app.repositories import approvals as approval_repo
from app.tools import slack
from app.tools.base import ToolError
from app.tools.integration_access import DatabaseIntegrationAccess

log = structlog.get_logger()

UNEXPECTED = "The alert could not be sent because something went wrong on the server."
TEST_TEXT = "This is a test. Approval requests from your AI agents will appear in this channel."


def _name(value: str) -> str:
    """A name people typed, on one line and unable to ping anyone or pose as a link."""
    return slack.prepare_text(" ".join(value.split()))


def request_text(org_id: uuid.UUID, approval_id: uuid.UUID, agent: str, tool: str) -> str:
    base = get_settings().frontend_url.rstrip("/")
    return (
        f"{_name(agent)} is asking to use {_name(tool)}. Nothing happens until someone decides.\n"
        f"<{base}/orgs/{org_id}/approvals/{approval_id}|Open the request>"
    )


async def send(maker: async_sessionmaker[AsyncSession], org_id: uuid.UUID, text: str) -> str | None:
    """Post `text` to the organization's alert channel and record how it went.

    Returns a safe message if it failed, and None if it was sent or alerts are off.
    """
    async with maker() as session:
        await use_tenant(session, org_id=org_id)
        found = await settings_repo.get_alert(session, org_id)
    if found is None:
        return None
    alert, _integration_name = found

    error: str | None = None
    try:
        integration = await DatabaseIntegrationAccess(maker, org_id).resolve(
            alert.integration_id, IntegrationProvider.SLACK
        )
        await slack.post_message(integration, alert.channel, text)
    except ToolError as exc:
        error = str(exc)
    except Exception as exc:
        # Only the kind of problem: the message could hold part of the request.
        log.error("approval_alert.crashed", org_id=str(org_id), kind=type(exc).__name__)
        error = UNEXPECTED
    async with maker() as session:
        await use_tenant(session, org_id=org_id)
        await settings_repo.record_result(session, org_id, error)
        await session.commit()
    return error


async def run_is_waiting(
    maker: async_sessionmaker[AsyncSession], org_id: uuid.UUID, run_id: uuid.UUID
) -> None:
    """Alert the organization about the approval this run just paused on. Never raises."""
    try:
        async with maker() as session:
            await use_tenant(session, org_id=org_id)
            if await settings_repo.get_alert(session, org_id) is None:
                return
            pending = await approval_repo.pending_for_run(session, run_id)
            row = await approval_repo.get_row(session, org_id, pending.id) if pending else None
        if row is None:
            return  # decided, or cancelled with its run, in the meantime
        tool = row.tool_name or row.approval.tool_key
        if await send(maker, org_id, request_text(org_id, row.approval.id, row.agent_name, tool)):
            log.warning("approval_alert.failed", org_id=str(org_id), run_id=str(run_id))
    except Exception as exc:
        log.error("approval_alert.crashed", org_id=str(org_id), kind=type(exc).__name__)
