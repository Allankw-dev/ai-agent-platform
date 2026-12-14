from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.context import OrgContext
from app.api.deps import SessionDep, require
from app.core.permissions import Permission
from app.schemas.approval_settings import ApprovalSettingsRead, ApprovalSettingsUpdate
from app.services import approval_settings as settings_service

router = APIRouter(prefix="/organizations/{org_id}/approval-settings", tags=["approvals"])

CanView = Annotated[OrgContext, Depends(require(Permission.APPROVALS_VIEW))]
CanManage = Annotated[OrgContext, Depends(require(Permission.ORG_UPDATE))]


@router.get("", response_model=ApprovalSettingsRead)
async def get_approval_settings(ctx: CanView, session: SessionDep) -> ApprovalSettingsRead:
    """Where approval alerts go, and whether a different person must approve."""
    return await settings_service.get(session, ctx)


@router.put("", response_model=ApprovalSettingsRead)
async def update_approval_settings(
    body: ApprovalSettingsUpdate, ctx: CanManage, session: SessionDep
) -> ApprovalSettingsRead:
    return await settings_service.update(session, ctx, body)


@router.post("/test", response_model=ApprovalSettingsRead)
async def send_test_alert(ctx: CanManage, session: SessionDep) -> ApprovalSettingsRead:
    """Send a test message to the saved Slack channel."""
    return await settings_service.send_test(session, ctx)
