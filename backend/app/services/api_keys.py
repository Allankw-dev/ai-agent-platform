"""API keys (Phase 6B): secrets that let a program call an organization's deployments.

The key is `apk_<8 hex>_<43 characters>`: a short public prefix to tell keys apart, then 32 random
bytes. It is shown **once**, when it is created or rotated. Only its SHA-256 hash is stored. The key
is long and random, so there is nothing to guess or brute-force; a salted slow hash would add cost
and no protection.

A key is revoked, never deleted, so the history stays. Rotating makes a new key with the same
settings and leaves the old one working until it is revoked, so a program can be switched over
without a gap.
"""

import hashlib
import re
import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.context import OrgContext
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.api_keys import ApiKey
from app.models.enums import ApiKeyScope, DeploymentStatus
from app.repositories import api_keys as key_repo
from app.repositories import deployments as deployment_repo
from app.schemas.api_key import ApiKeyCreate, ApiKeyCreated, ApiKeyRead
from app.services import audit

KEY_PATTERN = re.compile(r"^apk_[0-9a-f]{8}_[A-Za-z0-9_-]{43}$")
MAX_ACTIVE_KEYS_PER_ORG = 100


def hash_key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def looks_like_key(token: str) -> bool:
    return KEY_PATTERN.fullmatch(token) is not None


def generate() -> tuple[str, str, str]:
    """A new key: (the key, its display prefix, its hash). Only the last two are ever stored."""
    prefix = f"apk_{secrets.token_hex(4)}"
    token = f"{prefix}_{secrets.token_urlsafe(32)}"
    return token, prefix, hash_key(token)


def status_of(key: ApiKey, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    if key.revoked_at is not None:
        return "revoked"
    if key.expires_at is not None and key.expires_at <= now:
        return "expired"
    return "active"


def _read(key: ApiKey, deployment_ids: list[uuid.UUID], creator: str | None) -> ApiKeyRead:
    return ApiKeyRead(
        id=key.id,
        name=key.name,
        prefix=key.prefix,
        scopes=[ApiKeyScope(scope) for scope in key.scopes],
        deployment_ids=None if key.all_deployments else deployment_ids,
        status=status_of(key),
        expires_at=key.expires_at,
        revoked_at=key.revoked_at,
        last_used_at=key.last_used_at,
        rate_limit_per_minute=key.rate_limit_per_minute,
        rotated_from_id=key.rotated_from_id,
        created_by_id=key.created_by_id,
        created_by_name=creator,
        created_at=key.created_at,
    )


def _not_found() -> ApiError:
    return ApiError(404, "api_key_not_found", "API key not found.")


async def _make(
    session: AsyncSession,
    ctx: OrgContext,
    *,
    name: str,
    scopes: list[ApiKeyScope],
    deployment_ids: list[uuid.UUID] | None,
    expires_at: datetime | None,
    rate_limit: int | None,
    rotated_from: uuid.UUID | None,
) -> tuple[ApiKey, str]:
    settings = get_settings()
    if rate_limit is not None and rate_limit > settings.api_key_max_rate_limit_per_minute:
        raise ApiError(
            422,
            "rate_limit_too_high",
            f"A key can be allowed at most {settings.api_key_max_rate_limit_per_minute} "
            "requests per minute.",
        )
    if await key_repo.count_active(session, ctx.org_id) >= MAX_ACTIVE_KEYS_PER_ORG:
        raise ApiError(
            409,
            "api_key_limit_reached",
            f"An organization can have at most {MAX_ACTIVE_KEYS_PER_ORG} active API keys. "
            "Revoke some first.",
        )
    for deployment_id in deployment_ids or []:
        deployment = await deployment_repo.get(session, ctx.org_id, deployment_id)
        if deployment is None:
            raise ApiError(404, "deployment_not_found", "Deployment not found.")
        if deployment.status is DeploymentStatus.RETIRED:
            raise ApiError(409, "deployment_retired", "A retired deployment cannot be called.")

    token, prefix, key_hash = generate()
    key = ApiKey(
        org_id=ctx.org_id,
        name=name,
        prefix=prefix,
        key_hash=key_hash,
        scopes=[scope.value for scope in scopes],
        all_deployments=deployment_ids is None,
        expires_at=expires_at,
        rate_limit_per_minute=rate_limit,
        created_by_id=ctx.user.id,
        rotated_from_id=rotated_from,
    )
    await key_repo.add(session, key, deployment_ids or [])
    return key, token


async def create(session: AsyncSession, ctx: OrgContext, body: ApiKeyCreate) -> ApiKeyCreated:
    key, token = await _make(
        session,
        ctx,
        name=body.name,
        scopes=body.scopes,
        deployment_ids=body.deployment_ids,
        expires_at=body.expires_at,
        rate_limit=body.rate_limit_per_minute,
        rotated_from=None,
    )
    await _audit_created(session, ctx, key, "api_key.created", body.deployment_ids)
    await session.commit()
    return _created(key, body.deployment_ids or [], ctx, token)


def _created(
    key: ApiKey, deployment_ids: list[uuid.UUID], ctx: OrgContext, token: str
) -> ApiKeyCreated:
    base = _read(key, deployment_ids, ctx.user.full_name or ctx.user.email)
    return ApiKeyCreated(**base.model_dump(), secret=token)


async def _audit_created(
    session: AsyncSession,
    ctx: OrgContext,
    key: ApiKey,
    action: str,
    deployment_ids: list[uuid.UUID] | None,
) -> None:
    # Never the key itself, and not even its hash.
    details: dict[str, object] = {
        "name": key.name,
        "prefix": key.prefix,
        "scopes": list(key.scopes),
        "deployments": "all" if deployment_ids is None else len(deployment_ids),
        "expires": key.expires_at.isoformat() if key.expires_at else None,
    }
    if key.rotated_from_id:
        details["rotated_from"] = str(key.rotated_from_id)
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action=action,
        resource_type="api_key",
        resource_id=key.id,
        details=details,
    )


async def get(session: AsyncSession, ctx: OrgContext, key_id: uuid.UUID) -> ApiKeyRead:
    key = await key_repo.get(session, ctx.org_id, key_id)
    if key is None:
        raise _not_found()
    ids = (await key_repo.deployment_ids_of(session, ctx.org_id, [key.id]))[key.id]
    return _read(key, ids, await key_repo.creator_name(session, key))


async def list_keys(
    session: AsyncSession, ctx: OrgContext, limit: int, offset: int
) -> tuple[list[ApiKeyRead], int]:
    rows, total = await key_repo.list_with_creator(session, ctx.org_id, limit, offset)
    ids = await key_repo.deployment_ids_of(session, ctx.org_id, [key.id for key, _ in rows])
    return [_read(key, ids[key.id], creator) for key, creator in rows], total


async def rotate(session: AsyncSession, ctx: OrgContext, key_id: uuid.UUID) -> ApiKeyCreated:
    """A new key with the same settings. The old one keeps working until it is revoked."""
    old = await key_repo.get(session, ctx.org_id, key_id)
    if old is None:
        raise _not_found()
    state = status_of(old)
    if state == "revoked":
        raise ApiError(409, "api_key_revoked", "A revoked key cannot be rotated. Create a new one.")
    if state == "expired":
        raise ApiError(
            409, "api_key_expired", "An expired key cannot be rotated. Create a new one."
        )
    ids = (await key_repo.deployment_ids_of(session, ctx.org_id, [old.id]))[old.id]
    restricted = None if old.all_deployments else ids
    key, token = await _make(
        session,
        ctx,
        name=old.name,
        scopes=[ApiKeyScope(scope) for scope in old.scopes],
        deployment_ids=restricted,
        expires_at=old.expires_at,
        rate_limit=old.rate_limit_per_minute,
        rotated_from=old.id,
    )
    await _audit_created(session, ctx, key, "api_key.rotated", restricted)
    await session.commit()
    return _created(key, ids if restricted is not None else [], ctx, token)


async def revoke(session: AsyncSession, ctx: OrgContext, key_id: uuid.UUID) -> ApiKeyRead:
    """Stop the key working, immediately and for good. Revoking twice changes nothing."""
    if await key_repo.get(session, ctx.org_id, key_id) is None:
        raise _not_found()
    if await key_repo.revoke(session, ctx.org_id, key_id):
        await audit.record(
            session,
            org_id=ctx.org_id,
            actor_id=ctx.user.id,
            action="api_key.revoked",
            resource_type="api_key",
            resource_id=key_id,
        )
    await session.commit()
    return await get(session, ctx, key_id)
