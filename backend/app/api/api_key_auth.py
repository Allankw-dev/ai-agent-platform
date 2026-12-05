"""Who is calling, when the caller is a program with an API key (Phase 6B).

Everything that goes wrong with the key itself (missing, malformed, unknown, revoked, expired)
gets the same 401, so nothing tells a guesser which part was wrong. A key that is genuine but not
allowed to do this gets a 403 (wrong scope) or a 404 (a deployment it may not call).
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.context import ApiKeyContext
from app.api.deps import SessionDep, bearer_scheme
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.rate_limit import RateLimiter, get_rate_limiter
from app.db.tenancy import use_tenant
from app.models.enums import ApiKeyScope
from app.repositories import api_keys as key_repo
from app.services import api_keys as key_service


def _invalid() -> ApiError:
    return ApiError(
        401,
        "invalid_api_key",
        "The API key is missing, invalid, expired or revoked.",
        headers={"WWW-Authenticate": 'Bearer realm="api"'},
    )


async def authenticate_api_key(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: SessionDep,
    response: Response,
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> ApiKeyContext:
    if credentials is None or not key_service.looks_like_key(credentials.credentials):
        raise _invalid()
    digest = key_service.hash_key(credentials.credentials)

    # Find the key by its hash: the session carries it, and the database shows that one row to
    # whoever holds it (see migration 0016). Nothing is known about an organization yet.
    await use_tenant(session, api_key_hash=digest)
    key = await key_repo.get_by_hash(session, digest)
    if key is None or key_service.status_of(key) != "active":
        raise _invalid()

    # From here on the request is scoped to the key's organization like any other.
    await use_tenant(session, org_id=key.org_id)
    deployment_ids = (
        None
        if key.all_deployments
        else frozenset((await key_repo.deployment_ids_of(session, key.org_id, [key.id]))[key.id])
    )
    limit = key.rate_limit_per_minute or get_settings().api_key_default_rate_limit_per_minute
    decision = await limiter.hit(f"apikey:{key.id}", limit)
    response.headers["X-RateLimit-Limit"] = str(decision.limit)
    response.headers["X-RateLimit-Remaining"] = str(decision.remaining)
    if not decision.allowed:
        raise ApiError(
            429,
            "rate_limited",
            "Too many requests for this API key. Wait and try again.",
            # Sent here because headers set on the dependency's response are dropped with it.
            headers={
                "Retry-After": str(decision.retry_after),
                "X-RateLimit-Limit": str(decision.limit),
                "X-RateLimit-Remaining": "0",
            },
        )

    if key.last_used_at is None or datetime.now(UTC) - key.last_used_at > key_repo.TOUCH_EVERY:
        # Its own short transaction, so a read that never commits still records the use.
        maker = async_sessionmaker(bind=session.bind, expire_on_commit=False)
        async with maker() as work:
            await use_tenant(work, org_id=key.org_id)
            await key_repo.touch(work, key.org_id, key.id)
            await work.commit()

    return ApiKeyContext(
        org_id=key.org_id,
        key_id=key.id,
        scopes=frozenset(ApiKeyScope(scope) for scope in key.scopes),
        deployment_ids=deployment_ids,
        rate_limit_per_minute=limit,
    )


def require_scope(scope: ApiKeyScope):  # type: ignore[no-untyped-def]
    async def dependency(
        key: Annotated[ApiKeyContext, Depends(authenticate_api_key)],
    ) -> ApiKeyContext:
        if scope not in key.scopes:
            raise ApiError(
                403, "insufficient_scope", f"This API key does not have the {scope.value} scope."
            )
        return key

    return dependency
