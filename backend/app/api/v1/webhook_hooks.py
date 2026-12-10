"""The public webhook address (Phase 6D): `POST /api/v1/hooks/{webhook_id}`.

No sign-in and no API key: a delivery proves itself with its signature (see
`core/webhook_signature.py` and `services/webhook_receiver.py`). The body is read in pieces and
the read stops at the size limit, so an oversized delivery is never held in memory whole.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response

from app.api.deps import RunDispatcher, SessionDep
from app.core.config import get_settings
from app.core.rate_limit import RateLimiter, get_rate_limiter
from app.schemas.webhook import DeliveryAccepted
from app.services import webhook_receiver

router = APIRouter(prefix="/hooks", tags=["webhook deliveries"])

RateLimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]


async def _read_body(request: Request, limit: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > limit:
        raise webhook_receiver.too_large()
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise webhook_receiver.too_large()
    return bytes(body)


@router.post(
    "/{webhook_id}",
    response_model=DeliveryAccepted,
    status_code=202,
    responses={200: {"description": "This event id was delivered before; nothing new started."}},
)
async def deliver(
    webhook_id: uuid.UUID,
    request: Request,
    response: Response,
    session: SessionDep,
    limiter: RateLimiterDep,
    dispatch: RunDispatcher,
    x_signature: Annotated[str | None, Header()] = None,
    x_event_id: Annotated[str | None, Header()] = None,
    content_type: Annotated[str | None, Header()] = None,
) -> DeliveryAccepted:
    """Start a run of the webhook's deployment for one signed JSON event.

    Send `X-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256(secret, "<t>.<event id>.<body>")>` and
    `X-Event-Id`. Answers `202` with the run's id, or `200` with the first run's id when the event
    id was delivered before. An unknown or switched-off webhook, a wrong signature and a stale time
    all answer the same `401`.
    """
    body = await _read_body(request, get_settings().webhook_max_body_bytes)
    accepted, created, headers = await webhook_receiver.receive(
        session,
        webhook_id,
        body=body,
        signature=x_signature,
        event_id=x_event_id,
        content_type=content_type,
        limiter=limiter,
        dispatch=dispatch,
    )
    response.headers.update(headers)
    if not created:
        response.status_code = 200
    return accepted
