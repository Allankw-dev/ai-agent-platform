from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.context import OrgContext
from app.api.deps import SessionDep, require
from app.core.permissions import Permission
from app.schemas.setup import SetupStatus
from app.services import setup as setup_service

router = APIRouter(prefix="/organizations/{org_id}", tags=["organizations"])


@router.get("/setup", response_model=SetupStatus)
async def get_setup_status(
    ctx: Annotated[OrgContext, Depends(require(Permission.AGENTS_VIEW))], session: SessionDep
) -> SetupStatus:
    """How far the organization has come with its first agent."""
    return await setup_service.status(session, ctx)
