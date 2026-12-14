"""An organization's approval settings: alerts in Slack, and requiring a different approver."""

from typing import Any

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.context import OrgContext
from app.core.errors import ApiError
from app.models.enums import IntegrationProvider, IntegrationStatus
from app.repositories import approval_settings as settings_repo
from app.repositories import integrations as integration_repo
from app.schemas.approval_settings import (
    ApprovalSettingsRead,
    ApprovalSettingsUpdate,
    SlackAlertRead,
    SlackAlertSet,
)
from app.schemas.integration import SlackConfig
from app.services import approval_alerts, audit


def _invalid(message: str) -> ApiError:
    return ApiError(422, "invalid_slack_alert", message)


async def get(session: AsyncSession, ctx: OrgContext) -> ApprovalSettingsRead:
    found = await settings_repo.get_alert(session, ctx.org_id)
    slack = None
    if found is not None:
        alert, name = found
        slack = SlackAlertRead(
            integration_id=alert.integration_id,
            integration_name=name,
            channel=alert.channel,
            last_attempt_at=alert.last_attempt_at,
            last_error=alert.last_error,
        )
    return ApprovalSettingsRead(
        require_separate_approver=await settings_repo.separate_approver_required(
            session, ctx.org_id
        ),
        slack=slack,
    )


async def _checked_channel(session: AsyncSession, ctx: OrgContext, wanted: SlackAlertSet) -> str:
    """The channel to alert, once the integration is known to be able to post there."""
    row = await integration_repo.get_row(session, ctx.org_id, wanted.integration_id)
    if row is None or row.integration.provider is not IntegrationProvider.SLACK:
        raise _invalid("Choose one of this organization's Slack integrations.")
    if row.integration.status is not IntegrationStatus.ACTIVE:
        raise _invalid("That Slack integration is disabled. Enable it under Integrations first.")
    if not row.has_credential:
        raise _invalid("That Slack integration has no bot token yet. Add it under Integrations.")
    channel = wanted.channel.strip().upper()
    try:
        allowed = SlackConfig.model_validate(row.integration.config).allowed_channels
    except ValidationError:
        allowed = []
    if channel not in allowed:
        raise _invalid("That channel is not on the Slack integration's list of allowed channels.")
    return channel


def _audit_view(settings: ApprovalSettingsRead) -> dict[str, Any]:
    return {
        "require_separate_approver": settings.require_separate_approver,
        "slack_channel": settings.slack.channel if settings.slack else None,
    }


async def update(
    session: AsyncSession, ctx: OrgContext, body: ApprovalSettingsUpdate
) -> ApprovalSettingsRead:
    before = await get(session, ctx)
    if body.slack is None:
        await settings_repo.delete_alert(session, ctx.org_id)
    else:
        channel = await _checked_channel(session, ctx, body.slack)
        same_place = (
            before.slack is not None
            and before.slack.integration_id == body.slack.integration_id
            and before.slack.channel == channel
        )
        if not same_place:
            await settings_repo.save_alert(session, ctx.org_id, body.slack.integration_id, channel)
    await settings_repo.set_separate_approver(session, ctx.org_id, body.require_separate_approver)
    after = await get(session, ctx)
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="approval_settings.updated",
        resource_type="organization",
        resource_id=ctx.org_id,
        details={"from": _audit_view(before), "to": _audit_view(after)},
    )
    await session.commit()
    return after


async def send_test(session: AsyncSession, ctx: OrgContext) -> ApprovalSettingsRead:
    """Post a test message, so a mistake shows up now and not when a decision is urgent."""
    if await settings_repo.get_alert(session, ctx.org_id) is None:
        raise ApiError(409, "slack_alert_not_set", "Save a Slack channel for the alerts first.")
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="approval_settings.test_sent",
        resource_type="organization",
        resource_id=ctx.org_id,
    )
    await session.commit()  # no transaction stays open while Slack answers
    maker = async_sessionmaker(bind=session.bind, expire_on_commit=False)
    error = await approval_alerts.send(maker, ctx.org_id, approval_alerts.TEST_TEXT)
    if error is not None:
        raise ApiError(502, "slack_alert_failed", error)
    return await get(session, ctx)
