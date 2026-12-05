import uuid

from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.services import run_events as event_service


async def sse_response(
    session: AsyncSession,
    org_id: uuid.UUID,
    run_id: uuid.UUID,
    after: int,
    last_event_id: str | None,
) -> StreamingResponse:
    """A run's events as server-sent events, for whoever may see the run.

    The caller has already checked that they may. The request's own database connection is given
    back first: the stream polls with short transactions of its own and must not hold one for as
    long as it stays open.
    """
    settings = get_settings()
    maker = async_sessionmaker(bind=session.bind, expire_on_commit=False)
    await session.rollback()
    frames = event_service.stream_events(
        maker,
        org_id=org_id,
        run_id=run_id,
        after=max(after, event_service.parse_last_event_id(last_event_id)),
        poll_seconds=settings.run_stream_poll_seconds,
        heartbeat_seconds=settings.run_stream_heartbeat_seconds,
        max_seconds=settings.run_stream_max_seconds,
    )
    return StreamingResponse(
        frames,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
