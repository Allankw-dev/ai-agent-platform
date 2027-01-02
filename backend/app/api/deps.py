import uuid
from collections.abc import Awaitable, Callable
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.context import OrgContext
from app.core.auth_server import AuthServer, SupabaseAuthServer
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.permissions import Permission, has_permission
from app.core.rate_limit import RateLimiter, get_rate_limiter
from app.core.security import AuthClaims, TokenVerifier
from app.db.session import get_session
from app.db.tenancy import use_tenant
from app.models.identity import User
from app.repositories import members as member_repo
from app.services import auth as auth_service
from app.services.approvals import ResumeDispatcher, celery_resume_dispatcher
from app.services.runs import Dispatcher, celery_dispatcher

bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache
def _build_verifier(supabase_url: str, reached_at: str, audience: str) -> TokenVerifier:
    keys_url = f"{reached_at}/auth/v1/.well-known/jwks.json"
    keys = jwt.PyJWKClient(keys_url, cache_keys=True, timeout=5)
    return TokenVerifier(keys, issuer=f"{supabase_url}/auth/v1", audience=audience)


def get_token_verifier() -> TokenVerifier:
    settings = get_settings()
    if not settings.supabase_url:
        raise ApiError(503, "auth_not_configured", "Authentication is not configured.")
    return _build_verifier(
        settings.supabase_url.rstrip("/"),
        (settings.supabase_internal_url or settings.supabase_url).rstrip("/"),
        settings.supabase_jwt_audience,
    )


def get_auth_server() -> AuthServer:
    settings = get_settings()
    key = settings.supabase_publishable_key
    if not settings.supabase_url or key is None:
        raise ApiError(503, "auth_not_configured", "Authentication is not configured.")
    reached_at = settings.supabase_internal_url or settings.supabase_url
    return SupabaseAuthServer(reached_at, key.get_secret_value())


def get_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
) -> AuthClaims:
    # Sync on purpose: FastAPI runs it in a worker thread, so fetching the key set
    # never blocks the event loop.
    if credentials is None:
        raise ApiError(
            401,
            "not_authenticated",
            "Authentication is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verifier.verify(credentials.credentials)


async def get_limited_claims(
    claims: Annotated[AuthClaims, Depends(get_claims)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> AuthClaims:
    """Counts a signed-in person's request, by account, before the database is touched.

    Only a valid token is counted, so nobody can use up someone else's allowance.
    """
    decision = await limiter.hit(
        f"user:{claims.user_id}", get_settings().user_rate_limit_per_minute
    )
    if not decision.allowed:
        raise ApiError(
            429,
            "rate_limited",
            "Too many requests. Wait a moment and try again.",
            headers={"Retry-After": str(decision.retry_after)},
        )
    return claims


async def get_current_user(
    claims: Annotated[AuthClaims, Depends(get_limited_claims)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    return await auth_service.get_or_provision_user(session, claims)


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_confirmed_email(
    claims: Annotated[AuthClaims, Depends(get_claims)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    server: Annotated[AuthServer, Depends(get_auth_server)],
    user: CurrentUser,
) -> User:
    """For actions that trust the user's email address (such as accepting an invitation).

    The token's email claim is not enough on its own: ask the Auth server whether the address was
    confirmed, and that it is the same account the token names. Fails closed.
    """
    if credentials is None:  # pragma: no cover - get_claims already rejected a missing token
        raise ApiError(401, "not_authenticated", "Authentication is required.")
    remote = await server.get_user(credentials.credentials)
    if remote.id != claims.user_id or remote.email != claims.email:
        raise ApiError(
            401,
            "invalid_token",
            "The access token is invalid or has expired.",
            headers={"WWW-Authenticate": 'Bearer error="invalid_token"'},
        )
    if not remote.email_confirmed:
        raise ApiError(
            403,
            "email_not_confirmed",
            "Confirm your email address before accepting an invitation.",
        )
    return user


ConfirmedUser = Annotated[User, Depends(require_confirmed_email)]

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_org_context(org_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> OrgContext:
    """Resolve {org_id} from the path for the signed-in user.

    This is the single place that decides a user may act within an organization: it checks
    membership, then tells the database which organization the rest of the request is scoped to.
    Non-members get 404 (not 403) so organization ids cannot be probed.
    """
    # Membership is readable with only the user context (see the RLS policies).
    role = await member_repo.get_role(session, org_id, user.id)
    if role is None:
        raise ApiError(404, "organization_not_found", "Organization not found.")
    await use_tenant(session, user_id=user.id, org_id=org_id)
    return OrgContext(user=user, org_id=org_id, role=role)


OrgCtx = Annotated[OrgContext, Depends(get_org_context)]


def require(permission: Permission) -> Callable[[OrgContext], Awaitable[OrgContext]]:
    """Dependency factory: the caller's role in the organization must grant `permission`."""

    async def dependency(ctx: OrgCtx) -> OrgContext:
        if not has_permission(ctx.role, permission):
            raise ApiError(403, "forbidden", "Your role does not allow this action.")
        return ctx

    return dependency


def get_run_dispatcher() -> Dispatcher:
    """How queued runs reach a worker. Tests override this dependency."""
    return celery_dispatcher


RunDispatcher = Annotated[Dispatcher, Depends(get_run_dispatcher)]


def get_resume_dispatcher() -> ResumeDispatcher:
    """Overridden in tests so no broker is needed."""
    return celery_resume_dispatcher


ResumeDispatcherDep = Annotated[ResumeDispatcher, Depends(get_resume_dispatcher)]
