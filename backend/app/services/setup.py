"""Progress of the guided setup, read from what exists so that it cannot be wrong."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.context import OrgContext
from app.repositories import agents as agent_repo
from app.repositories import runs as run_repo
from app.schemas.setup import SetupStatus
from app.services import ai_connections as ai_connection_service


async def status(session: AsyncSession, ctx: OrgContext) -> SetupStatus:
    ai = await ai_connection_service.status(session, ctx)
    return SetupStatus(
        ai_ready=ai.platform_key or ai.connected,
        agent_id=await agent_repo.newest_runnable_id(session, ctx.org_id),
        answered=await run_repo.any_succeeded(session, ctx.org_id),
    )
