from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.context import OrgContext
from app.api.deps import SessionDep, require
from app.core.permissions import Permission
from app.schemas.ai_connection import AiStatus
from app.services import ai_connections as ai_connection_service

router = APIRouter(prefix="/organizations/{org_id}", tags=["integrations"])


@router.get("/ai-status", response_model=AiStatus)
async def get_ai_status(
    ctx: Annotated[OrgContext, Depends(require(Permission.AGENTS_VIEW))], session: SessionDep
) -> AiStatus:
    """Whether agents can run here. Everyone may ask: it names no connection and no key."""
    return await ai_connection_service.status(session, ctx)
