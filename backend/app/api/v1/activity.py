from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.context import OrgContext
from app.api.deps import SessionDep, require
from app.core.permissions import Permission
from app.schemas.activity import ActivityAbout, ActivityPage
from app.services import activity as activity_service

router = APIRouter(prefix="/organizations/{org_id}/activity", tags=["activity"])


@router.get("", response_model=ActivityPage)
async def list_activity(
    ctx: Annotated[OrgContext, Depends(require(Permission.ACTIVITY_VIEW))],
    session: SessionDep,
    about: ActivityAbout | None = None,
    before: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> ActivityPage:
    """What the agents did and who allowed it, newest first."""
    return await activity_service.read(session, ctx, about=about, before=before, limit=limit)
